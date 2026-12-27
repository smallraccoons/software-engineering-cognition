#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""认知螺旋闭环·授权触发器（R230）：不依赖任何 AI 工具 / WorkBuddy。

用户 2026-12-12 补充第 2 条：自动体检不能依赖 AI 工具，或必须由认知插件主动触发，
且不是每个人都装 WorkBuddy。第一性裁定：
  - 保持 D-03 判例「插件不自启，由用户/宿主发起」——触发器只是把「发起」显式化，
    不是让插件自己决定何时跑。
  - 运行载体降级为 Python 标准库 + 本地脚本；cron / Windows 任务计划 / CI 只需
    调一个 CLI。AI 不是依赖，只是可选的更高阶审视者。
  - 语义审视无法由纯脚本完成 → 诚实降级为「机械审视」，输出 candidate 而非结论，
    不假称『独立审视已完成』。真正的语义证伪仍由人或 AI 异步补做（可离线）。

授权档：
  observe (默认) 只读；govern 可重建派生 + 登记检视载体；repair 默认拒绝，需逐次授权。
  外部动作任何档位都不执行。

用法：
  python scripts/spiral_run.py --run                       # observe，只读体检
  python scripts/spiral_run.py --run --profile govern      # 授权重建派生
  python scripts/spiral_run.py --emit-schedule cron        # 打印 crontab 行
  python scripts/spiral_run.py --emit-schedule windows     # 打印 schtasks 命令
  python scripts/spiral_run.py --emit-schedule github      # 打印 GitHub Actions job
  python scripts/spiral_run.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import ENGINE_ROOT as _ENGINE_ROOT  # noqa: E402,F401（SS/R161：引擎资产只从引擎解析）
from paths import state_root as _state_root  # noqa: E402（R245：状态根唯一由 paths.state_root 解析）

ENG = _ENGINE_ROOT
# R161/R245：ENG=引擎资产（脚本所在），STATE=认知史/台账/收据（回执 source_root 或自身）。
# 安装镜像无状态，此前把 ENG 当 STATE 读 specimens-state/授权/收据，直接产出 RV-M0 假 error，
# 连 --selftest 都因读不到 ENG/archive/governance/spiral-authorization.json 而崩。
# 判例：hook_adapter/harvest/gap_probe 早已走 paths.state_root，此处补齐 straggler。
STATE, STATE_BASIS = _state_root(ENG)
# R384：ENG/STATE 同源时，子进程必须从**状态根**执行。
# 此前 _run_py 一律从 ENG 载入脚本与模块；安装点 C: 下 ENG 版 cognition_gate /
# cognition_topology 用自身 ENG 找 STATE 资产，产出 7 条假 ERR 与 selftest 15/21
# （同源执行实测降到 2 条真实 ERR、22/22）。这不是改写 ENGINE_ROOT——引擎根仍由
# 脚本位置推断；这是选择与回执状态同源的引擎实例。源仓不可达时回落 ENG，可回退。
def _exec_root():
    if STATE_BASIS == "receipt" and (STATE / "scripts" / "cognition_gate.py").is_file():
        return STATE
    return ENG


EXEC = _exec_root()
AUTH = STATE / "archive" / "governance" / "spiral-authorization.json"
VERDICT = STATE / "archive" / ".gate-verdict.json"
REPORT = STATE / "archive" / "governance" / "spiral-last-run.json"

SELFTESTS = [
    ("decision_scope", "scripts/decision_scope.py"),
    ("task_priority", "scripts/task_priority.py"),
    ("cognition_topology", "scripts/cognition_topology.py"),
    ("time_dependence", "scripts/time_dependence.py"),
    ("sources", "scripts/sources.py"),
    ("rulings", "scripts/rulings.py"),
    ("disposition_chain", "scripts/disposition_chain.py"),
]


# ---------- 授权（纯函数，可自证） ----------

def default_authorization():
    """全新安装无授权文件时的最小可用口径：observe 可读，其余 fail-closed。"""
    return {
        "schema": 1,
        "principle": "D-03：插件不自启；无授权文件时只给只读体检",
        "granted_by": "builtin-default",
        "revoked": False,
        "scopes": {
            "observe": {"allowed": True,
                        "actions": ["gate_read", "selftest", "warn_set_diff", "decision_plan",
                                    "mechanical_review", "topology_stats", "report_stdout"]},
            "govern": {"allowed": False},
            "repair": {"allowed": False},
        },
        "external_actions": {"allowed": False},
        "ai_review": {"enabled": False, "provider": "", "authorized_by": "",
                      "note": "R231：AI 语义审视默认关闭；配 provider+authorized_by+enabled 后才启用。"},
        "note": "首次安装即可观察；要 govern/repair 须显式落授权文件。",
    }


def authorize_profile(auth, profile, mechanism=None, revert=None):
    """返回 (ok, reason)。无授权即拒绝，不静默降级为 observe。"""
    if not isinstance(auth, dict):
        return False, "授权文件不可解析"
    if auth.get("revoked") is True:
        return False, "授权已撤销（revoked=true）"
    scopes = auth.get("scopes") or {}
    sc = scopes.get(profile)
    if not sc or sc.get("allowed") is not True:
        return False, "profile=%s 未授权（默认 fail-closed）" % profile
    if profile == "repair":
        if not mechanism or not revert:
            return False, "repair 需逐次给出 --mechanism 与 --revert（四要素）"
        if not sc.get("granted_by") or not sc.get("mechanism"):
            return False, "repair 授权文件缺 granted_by/mechanism，属伪造授权"
    ext = auth.get("external_actions") or {}
    if ext.get("allowed") is True:
        return False, "授权文件允许外部动作，违反硬边界"
    return True, "profile=%s 已授权：%s" % (profile, sc.get("note", ""))


def action_allowed(auth, profile, action):
    if profile == "repair":
        return True
    sc = ((auth.get("scopes") or {}).get(profile) or {}).get("actions") or []
    return action in sc


# ---------- 步骤（纯函数 + 子进程，不依赖任何 AI） ----------

def normalize_gate(d):
    """把 gate --json 的 ok/errors/warnings 模式归一为收据模式；两口径都保留。"""
    if not isinstance(d, dict):
        return None
    return {
        "status": "PASS" if d.get("ok") is True else "FAIL",
        "ok": d.get("ok"),
        "exit_code": d.get("exit_code"),
        "n_err": len(d.get("errors") or []) if "errors" in d else d.get("n_err"),
        "n_warn": len(d.get("warnings") or []) if "warnings" in d else d.get("n_warn"),
        "warns": d.get("warnings") or d.get("warns") or [],
        "errors": d.get("errors") or d.get("errs") or [],
        "verdict_receipt": d.get("verdict_receipt"),
    }


def extract_json(text):
    """从可能带前后缀的输出里解析首个完整 JSON 对象；解析失败返回 None。"""
    i = (text or "").find("{")
    if i < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[i:])
        return obj
    except (ValueError, TypeError):
        return None


def warn_set_diff(cur, prev):
    """WARN 集合差集（不是计数）。"""
    def keyed(ws):
        out = set()
        for w in ws or []:
            if isinstance(w, dict):
                out.add(str(w.get("m") or w.get("k") or w.get("type") or json.dumps(w, sort_keys=True))[:160])
            else:
                out.add(str(w)[:160])
        return out
    c, p = keyed(cur), keyed(prev)
    return {"added": sorted(c - p), "removed": sorted(p - c), "n_added": len(c - p), "n_removed": len(p - c)}


def _run_py(script, *args, limit=3000):
    """limit 必须覆盖结构化输出：截断 JSON 会让摘要静默变 None（R230 实跑抓出）。"""
    # 动态目标运行时守卫：禁止 subprocess 指向执行根 scripts/ 之外的任何东西
    target = (EXEC / script).resolve()
    if EXEC.resolve() not in target.parents or not target.is_file():
        return {"script": script, "rc": 126, "out": "", "err": "非执行根脚本目标，拒绝执行"}
    try:
        r = subprocess.run([sys.executable, str(EXEC / script), *args],
                           cwd=str(EXEC), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        return {"script": script, "rc": r.returncode,
                "out": (r.stdout or "")[-limit:], "err": (r.stderr or "")[-1200:]}
    except subprocess.TimeoutExpired:
        return {"script": script, "rc": 124, "out": "", "err": "TIMEOUT"}
    except OSError as exc:
        return {"script": script, "rc": 125, "out": "", "err": str(exc)}


def mechanical_review(state_root=ENG):
    """机械审视候选：只给可复算证据，不给『语义已证伪』的结论。"""
    state_root = Path(state_root)
    cand = []
    try:
        sys.path.insert(0, str(state_root / "scripts"))
        import verdict, specimens
        # 同源比较：收据 source_hash 是「认知源」口径，impl_hash 是「判据实现」口径，
        # 两者不同量纲——混比会造出永久假过期（R230 实跑抓出）。
        # R245：收据必须与派生产物同根。此前 probe() 无参 → verdict 内部走 paths.eng()
        # 读 ENGINE_ROOT，而 specimens-state 从 state_root 读，构成双源；镜像安装点下
        # 两根分离即假 RV-M0/RV-M1。显式传 state_root 收束为单源。
        stt, reason, key = verdict.probe(at=str(state_root))
        if stt != "PASS":
            cand.append({"id": "RV-M1", "level": "warn",
                         "claim": "收据非PASS（%s）" % stt, "evidence": reason,
                         "action": "重跑全量门禁后再宣称任何『已修复』"})
        st = json.loads((state_root / "archive" / ".specimens-state.json").read_text(encoding="utf-8"))
        if st.get("src_hash") != specimens.src_hash(str(state_root)):
            cand.append({"id": "RV-M2", "level": "warn", "claim": "回归集状态失配",
                         "evidence": "state=%s now=%s" % (st.get("src_hash", "")[:12],
                                                           specimens.src_hash(str(state_root))[:12]),
                         "action": "按正规入口重跑 specimens --run，禁手改状态文件"})
        # RV-M8（R231 编辑事务律，归 A2 触发≠消费）：红形态清单的 src_hash 与现行源码失配
        # ＝「重扫后源码又改」= 触发了重扫但未消费出稳定派生（白耗算力）。
        # 这是 A2 在编辑工作流域的消费层证据；与 RV-M2(回归集) 是不同派生产物，不重复。
        import negderived as _nd
        _na = _nd.audit()
        if _na.get("stale"):
            cand.append({"id": "RV-M8", "level": "warn",
                         "claim": "编辑未收敛：红形态清单与源码失配（重扫白费）",
                         "evidence": "清单=%s 现行=%s" % (str(_na.get("doc_hash", ""))[:12],
                                                        str(_na.get("cur", ""))[:12]),
                         "action": "批量收敛所有源码编辑后，一次性 negderived --scan；事务内不重扫"})
    except Exception as exc:
        cand.append({"id": "RV-M0", "level": "error", "claim": "机械审视自身执行异常",
                     "evidence": repr(exc)[:200], "action": "先修审视器，不得据此判绿"})

    tp = state_root / "archive" / ".cognition-topology.json"
    if tp.exists():
        try:
            sys.path.insert(0, str(state_root / "scripts"))
            import cognition_topology as CT
            g = json.loads(tp.read_text(encoding="utf-8"))
            m = CT.metrics(g)
            if m["n_stale"] or m["n_duplicate"]:
                cand.append({"id": "RV-M3", "level": "warn", "claim": "认知拓扑有断链/重复边",
                             "evidence": "stale=%d dup=%d" % (m["n_stale"], m["n_duplicate"]),
                             "action": "检查权威源锚点，不手改派生图"})
            if m["orphans"]:
                cand.append({"id": "RV-M4", "level": "observe", "claim": "孤儿认知载体",
                             "evidence": ",".join(m["orphans"][:8]),
                             "action": "人工判定是否为真实孤儿，不为凑图造边"})
            if CT._sources_hash()[0] != g.get("source_hash"):
                cand.append({"id": "RV-M5", "level": "warn", "claim": "拓扑图为旧快照",
                             "evidence": "权威源已变", "action": "cognition_topology --build"})
            # RV-T1（R234 拓扑边语义证伪）：强语义边只作窄候选交 L1，脚本不自裁语义真伪。
            # 样板边/文件路径/空note 三类不造（agent 取证 + R233 审视，避免假阳性）。
            cand.extend(CT.semantic_edge_candidates(g, state_root))
        except Exception as exc:
            cand.append({"id": "RV-M3E", "level": "error", "claim": "拓扑审视异常",
                         "evidence": repr(exc)[:200], "action": "审视器 fail-closed"})

    # 完成证据 source 可复算检查（不联网，只看本地语法与落盘凭据）
    q = state_root / "archive" / "governance" / "task-queue.json"
    if q.exists():
        try:
            d = json.loads(q.read_text(encoding="utf-8"))
            for t in d.get("tasks") or []:
                for ev in t.get("evidence") or []:
                    s = str(ev.get("source") or "")
                    # source 允许复合形式 "file:xxx + gate:yyy"：只验首个 file: token，
                    # 否则把合法的复合凭据误报成 18 条假缺口（R230 实跑抓出）。
                    first = s.split()[0] if s else ""
                    if first.startswith("file:"):
                        first = "file:" + re.split(r"[\s+#]", first[5:], maxsplit=1)[0]
                        import glob
                        rel = first[5:]
                        hit = glob.glob(str(state_root / rel)) if "*" in rel else [str(state_root / rel)]
                        if not any(Path(x).exists() for x in hit):
                            cand.append({"id": "RV-M6", "level": "error",
                                         "claim": "完成证据指向不存在文件",
                                         "evidence": "task=%s src=%s" % (t.get("id"), first),
                                         "action": "撤销 done 判定，补真实 source"})
                    if s.startswith("api:") and not (state_root / "archive/governance/pr-22388-evidence.json").exists():
                        cand.append({"id": "RV-M7", "level": "warn",
                                     "claim": "API 完成证据未落盘",
                                     "evidence": "task=%s" % t.get("id"),
                                     "action": "落原始回执，不以会话取数自证"})
        except Exception as exc:
            cand.append({"id": "RV-M6E", "level": "error", "claim": "队列审视异常",
                         "evidence": repr(exc)[:200], "action": "fail-closed"})
    return cand


# ---------- 认知挖掘接入（R465 螺旋自动化挖掘） ----------
# 第一性：螺旋是闭环，挖掘是闭环的核心活动而非独立手动活动。此前
# active_cognition_loop.mine/scan（四源：消融/机械动作/矛盾/crosscut）只能手动
# --write 触发，螺旋自动环（run_spiral）只产缺陷候选（RV-M*）不挖认知。接入＝
# 每轮螺旋自动挖掘→按优先级（support×层级）呈现关键候选→govern 档回流落盘。
# 非实例修复：改螺旋机制本身，惠及所有未来轮，非逐轮手动挖。

def _prioritize_mining(items):
    """挖掘候选优先级：关键节点（role=key 或 level=META_MECHANISM）按 support 降序。
    第一性：优先级＝证据强度(support)×层级(元机制高于机制)——深度内化先看关键节点。
    纯函数·可单测·不依赖扫描结果（判别案用合成 items 锚定）。"""
    keys = [i for i in (items or [])
            if i.get("role") == "key" or i.get("level") == "META_MECHANISM"]
    keys.sort(key=lambda i: (-int(i.get("support", 0) or 0),
                             0 if i.get("level") == "META_MECHANISM" else 1))
    return [{"id": i.get("id"), "level": i.get("level"),
             "support": i.get("support"), "mode": i.get("mode"),
             "object": i.get("object")} for i in keys[:8]]


def cognition_mining(state_root=ENG, write=False):
    """认知挖掘接入螺旋（R465）：调 active_cognition_loop.scan 产候选。
    observe 档 write=False 只读呈现；govern/repair 档 write=True 回流落盘
    .active-cognition-loop.json（派生产物·循授权档纪律）。
    fail-safe：挖掘自身异常不阻断螺旋（返回 ok=False·不假称已挖）。"""
    try:
        sys.path.insert(0, str(Path(state_root) / "scripts"))
        import active_cognition_loop as ACL
        d = ACL.scan(write=write, root=str(state_root))
        items = d.get("items") or []
        return {"ok": True,
                "n_items": d.get("n_items", len(items)),
                "n_key": d.get("n_key", 0),
                "n_decision": d.get("n_decision", 0),
                "n_exec": d.get("n_exec", 0),
                "key_candidates": _prioritize_mining(items),
                "validation_err": len(((d.get("validation") or {}).get("errors")) or []),
                "written": bool(write),
                "source": "active_cognition_loop.scan"}
    except Exception as exc:
        return {"ok": False, "error": repr(exc)[:200], "written": bool(write),
                "key_candidates": [], "source": "active_cognition_loop.scan"}


# ---------- 内化深度＋回流消费（R465 元机制制度化） ----------
# 第一性：元机制「在实践中获得认知→根据优先级深度内化」的三条腿——内化深度
# （absorption_depth·1-2-3 渐进吸收：stage1/2/3）＋回流（reflow_guard·认知是否落产生层机制）
# ＋统一真吸收评价（absorption_engagement·落地且复用率·形式落地判红engagement=0）
# ——须被螺旋每轮观测，否则「记下却未深内化/未回流/形式落地」永不可见。
# 此前机制建好却无门禁/他机制消费＝死骨架（声明不消费）。接入螺旋自动环＝
# 真被机制消费（制度化），且非实例：改螺旋机制惠及所有未来轮。

def cognition_internalization(state_root=ENG):
    """内化深度＋回流消费＋统一真吸收评价（R465/R467）：调 absorption_depth＋reflow_guard
    ＋absorption_engagement 产螺旋可读信号。吸收＝stage_counts(1/2/3)·stuck_warn；
    回流＝reflowed/weak/missing·coverage；真吸收＝落地且复用率·形式落地判红数(engagement=0)。
    fail-safe：任腿异常不阻断螺旋（诚实标 ok=False·不假称已内化/已回流）。"""
    out = {"ok": True}
    scripts = str(Path(state_root) / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        import absorption_depth as AD
        s = (AD.scan(state_root).get("summary") or {})
        out["absorption"] = {"ok": True, "stage_counts": s.get("stage_counts", {}),
                             "refs_total": s.get("refs_total", 0),
                             "refs_with_reuse": s.get("refs_with_reuse", 0),
                             "stuck_warn": s.get("stuck_warn", 0)}
    except Exception as exc:
        out["absorption"] = {"ok": False, "error": repr(exc)[:160]}
    try:
        import reflow_guard as RG
        results, _p = RG.scan(state_root)
        s = RG.summarize(results)
        out["reflow"] = {"ok": True, "total": s.get("total", 0),
                         "reflowed": s.get("reflowed", 0), "weak": s.get("weak", 0),
                         "missing": s.get("missing", 0),
                         "coverage": round(float(s.get("coverage", 0.0)), 1)}
    except Exception as exc:
        out["reflow"] = {"ok": False, "error": repr(exc)[:160]}
    try:
        import absorption_engagement as AE
        rep = AE.evaluate(state_root)
        out["engagement"] = {"ok": True,
                             "true_absorption_rate": rep.get("true_absorption_rate", 0.0),
                             "absorbed": len(rep.get("absorbed", [])),
                              "absorbed_practice_verified": len(rep.get("absorbed_practice_verified", [])),
                              "gv_verified_not_landed": len(rep.get("gv_verified_not_landed", [])),
                             "formal_landing_red": len(rep.get("red_formal_landing", [])),
                             "dormant_stuck": len(rep.get("red_dormant_stuck", [])),
                             "positions": rep.get("positions", {})}
    except Exception as exc:
        out["engagement"] = {"ok": False, "error": repr(exc)[:160]}
    # R472：端到端验证链合拢（loop_closure）——逐认知五段（假设/应用/观察/验证/回流）
    # ＋合拢环（验证∧回流）。信息腿（不阻断螺旋 ok）：让端到端合拢率成每轮被消费
    # 信号·脱死骨架。fail-safe：异常诚实标 ok=False·不假称已合拢。
    try:
        import loop_closure as LC
        lc = LC.evaluate(state_root)
        _lsc = lc.get("stage_counts") or {}
        out["loop_closure"] = {"ok": True, "total": lc.get("total", 0),
                               "closed_loop": lc.get("closed_loop_count", 0),
                               "hypothesis": _lsc.get("hypothesis", 0),
                               "applied": _lsc.get("applied", 0),
                               "observed": _lsc.get("observed", 0),
                               "verified": _lsc.get("verified", 0),
                               "reflowed": _lsc.get("reflowed", 0),
                               "frontier": lc.get("frontier_distribution", {})}
    except Exception as exc:
        out["loop_closure"] = {"ok": False, "error": repr(exc)[:160]}
    # R474 非实例修复：自反闭环腿——上行回流入口机制化兜底。
    # 根因＝轮次工作认知回流无强制（PIL decide 强制 cognition_ref·轮次工作无），
    # mine() 五源全机制层·实践层源（轮次工作产生之认知）不在挖掘面。
    # 此腿使「轮次工作认知闭合」（reflowed/declared/gap 三态）每轮被消费（脱死骨架）。
    # 信息腿（不阻断螺旋 ok·对齐 loop_closure）。fail-safe：异常诚实标 ok=False。
    try:
        import reflexivity_closure as RCX
        rc = RCX.evaluate(state_root)
        out["reflexivity"] = {"ok": bool(rc.get("ok")),
                              "rounds_total": rc.get("rounds_total", 0),
                              "reflowed": rc.get("reflowed", 0),
                              "declared": rc.get("declared", 0),
                              "gaps": rc.get("gaps", 0),
                              "closure_rate": rc.get("closure_rate", 0.0),
                              "recent_gaps": rc.get("recent_gaps", [])}
    except Exception as exc:
        out["reflexivity"] = {"ok": False, "error": repr(exc)[:160]}
    # R474 非实例修复：实践回流腿——SOP 123 三态纪律推广到实践认知（PR＋收割）飞轮。
    # 根因＝实践认知产生/收割后是否回流不可见（收割死骨架/PR 缺口不可见），
    # mine() 五源全机制层·实践层回流缺口不在挖掘面。此腿使「实践认知回流」每轮被消费（脱死骨架）。
    # 信息腿（不阻断螺旋 ok）。fail-safe：异常诚实标 ok=False·不假称已审计。
    try:
        import practice_reflow as PRF
        pr = PRF.evaluate(state_root)
        out["practice_reflow"] = {"ok": bool(pr.get("ok")),
                                  "pr_total": pr.get("pr_total", 0),
                                  "pr_reflowed": pr.get("pr_reflowed", 0),
                                  "pr_gaps": pr.get("pr_gaps", 0),
                                  "harvest_total": pr.get("harvest_total", 0),
                                  "harvest_landed": pr.get("harvest_landed", 0),
                                  "harvest_pending": pr.get("harvest_pending", 0),
                                  "flywheel_rate": pr.get("flywheel_rate", 0.0)}
    except Exception as exc:
        out["practice_reflow"] = {"ok": False, "error": repr(exc)[:160]}
    # R474 非实例修复：回流搬运腿——reflow_transport 脱死骨架（R466 建而零消费＝声明不消费）。
    # 根因＝dormant 认知搬运提案（R-132 搬运路径律×M-93 三态分流）建好却无人消费，
    # 「dormant 认知搬运」永不可见。此腿使它每轮被消费（只读 build_registry·不写台账·脱死骨架）。
    # 信息腿（不阻断螺旋 ok）。fail-safe：异常诚实标 ok=False·不假称已搬运。
    try:
        import reflow_transport as RT
        rt = RT.build_registry(state_root)
        _rts = rt.get("summary") or {}
        _st = _rts.get("by_transport_status") or {}
        _sf = _rts.get("by_surface") or {}
        _cons = rt.get("conservation") or {}
        out["reflow_transport"] = {"ok": True,
                                   "total": _rts.get("total", 0),
                                   "pending": _st.get("待搬", 0),
                                   "done": _st.get("已搬", 0),
                                   "unfit": _st.get("不宜搬", 0),
                                   "machine_surface": _sf.get("machine", 0),
                                   "human_surface": _sf.get("human", 0),
                                   "transport_executed": _cons.get("transport_executed", False),
                                   "ledger_unchanged": _cons.get("ledger_unchanged", False)}
    except Exception as exc:
        out["reflow_transport"] = {"ok": False, "error": repr(exc)[:160]}
    out["ok"] = bool(out["absorption"].get("ok") and out["reflow"].get("ok")
                     and out["engagement"].get("ok"))
    return out


def disposition_chain_scan(state_root=ENG):
    """存量处置链假闭环检测（R466）：把 disposition_chain 接入螺旋自动环（同 5b/5c 模式）。

    母规则 M-225「只扫描/只报数/只waive挂账均不闭环」＋R-132「修写入点须给存量搬运路径」。
    检测：容量段被观测 EXCEEDED 却治理记录零处置字节＝假闭环（感知环在转、处置环断·
    R466 references 从 405063 裸涨至 522559 即活体）。
    fail-safe：异常不阻断螺旋（诚实标 ok=False·不假称已检测）。"""
    out = {"ok": True}
    scripts = str(Path(state_root) / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        import disposition_chain as DC
        v = DC.check_dispositions(state_root)
        agg = DC.summarize(v)
        out["false_closures"] = len(v)
        out["by_segment"] = {seg: d["rounds"] for seg, d in sorted(agg.items())}
        out["exits"] = list(DC.EXITS)
    except Exception as exc:
        out["ok"] = False
        out["error"] = repr(exc)[:160]
    return out


# ---------- 可选 AI 语义审视（R231 用户澄清） ----------
# 原则：插件不 import AI SDK、不自启、不持密钥；AI 是**调用方可配置能力**。
# 运行体只做两件事：产出标准审视请求载荷（emit_review_request）、校验并消费
# 带凭据的回填裁定（apply_review_result）。用不用 AI、用哪个 AI 全在授权文件。

def ai_review_config(auth):
    """读取可选 AI 审视配置，默认关闭。启用须三要素齐（provider/authorized_by/enabled）。"""
    cfg = (auth or {}).get("ai_review") or {}
    enabled = (cfg.get("enabled") is True and bool(str(cfg.get("provider") or "").strip())
               and bool(str(cfg.get("authorized_by") or "").strip()))
    return {"enabled": enabled, "provider": cfg.get("provider") or "",
            "authorized_by": cfg.get("authorized_by") or "",
            "config_present": bool(cfg), "raw": cfg}


def emit_review_request(candidates, auth=None):
    """导出语义证伪请求载荷：候选清单 + 每条的判据/证据/期望回填结构。
    纯函数，不联网、不 import AI；任何宿主（人或 AI）都能消费此载荷。"""
    cfg = ai_review_config(auth)
    return {
        "schema": "cognition-review-request-1",
        "principle": "D-03 插件不自启、不裁定语义真伪；本载荷供外部审视，回填须带 reviewer/evidence 凭据。",
        "ai_review_enabled": cfg["enabled"],
        "provider": cfg["provider"] if cfg["enabled"] else "",
        "items": [
            {"id": c.get("id"), "level": c.get("level"), "claim": c.get("claim"),
             "evidence": c.get("evidence"), "suggested_action": c.get("action"),
             "required_verdict": ["TRUE", "FALSE", "UNCERTAIN"],
             "required_fields": ["verdict", "reason", "evidence", "reviewer"]}
            for c in (candidates or [])
        ],
        "response_schema": {
            "schema": "cognition-review-result-1",
            "reviews": [{"id": "候选id", "verdict": "TRUE|FALSE|UNCERTAIN",
                         "reason": "理由", "evidence": "可复算凭据", "reviewer": "审视者标识"}],
        },
        "note": "verdict=TRUE 表示候选是真实缺陷；FALSE 表示误报；UNCERTAIN 保留候选、不判绿。"
                "无 evidence 或 reviewer 的条目在 apply_review_result 中被拒收。"
    }


def apply_review_result(auth, candidates, result):
    """校验并消费外部审视回填：返回 (accepted, rejected, err)。
    守门：①ai_review 已配置且授权 ②回填结构合法 ③每条带 verdict/reason/evidence/reviewer ④id 命中候选。
    UNCERTAIN 或缺凭据一律不采纳为『已证伪』，保留原候选（fail-closed，不压绿）。"""
    cfg = ai_review_config(auth)
    if not cfg["enabled"]:
        return [], [], "ai_review 未启用（须 provider+authorized_by+enabled=true 三要素齐）"
    if not isinstance(result, dict) or result.get("schema") != "cognition-review-result-1":
        return [], [], "回填 schema 不符（须 cognition-review-result-1）"
    known = {c.get("id") for c in (candidates or [])}
    accepted, rejected = [], []
    for r in result.get("reviews") or []:
        if not isinstance(r, dict):
            rejected.append({"id": "?", "why": "条目非对象"})
            continue
        rid = r.get("id")
        missing = [k for k in ("verdict", "reason", "evidence", "reviewer")
                   if not str(r.get(k) or "").strip()]
        if rid not in known:
            rejected.append({"id": rid, "why": "id 未命中候选"})
        elif missing:
            rejected.append({"id": rid, "why": "缺字段 " + ",".join(missing)})
        elif r["verdict"] not in ("TRUE", "FALSE", "UNCERTAIN"):
            rejected.append({"id": rid, "why": "verdict 非法"})
        elif r["verdict"] == "UNCERTAIN":
            rejected.append({"id": rid, "why": "UNCERTAIN 保留候选，不采纳为已证伪"})
        else:
            accepted.append({k: r[k] for k in ("id", "verdict", "reason", "evidence", "reviewer")})
    return accepted, rejected, None


def run_spiral(auth, profile, project=None, with_regression=False, mechanism=None, revert=None):
    ok, why = authorize_profile(auth, profile, mechanism, revert)
    if not ok:
        return {"ok": False, "reason": why, "profile": profile}

    report = {"ok": True, "profile": profile, "why": why, "steps": []}

    # 1 门禁读取
    # R245：全量门禁的「状态根」与「被审计项目」是两个作用域。此前只传 --project，
    # 门禁在镜像安装点下把无状态的 ENG 当状态根 → rc=2 假阻断。显式传解析后的 STATE。
    gate = _run_py("scripts/cognition_gate.py", "--json", "--project",
                   str(project or ENG), "--state", str(STATE), limit=400000)
    report["steps"].append({"step": "gate", "rc": gate["rc"], "err": gate["err"][:400]})
    if gate["rc"] == 0:
        try:
            d = normalize_gate(extract_json(gate["out"]))
            report["gate"] = d
            vd = json.loads(VERDICT.read_text(encoding="utf-8")) if VERDICT.exists() else {}
            report["warn_diff"] = warn_set_diff(d.get("warns"), (vd.get("prev") or {}).get("warns"))
        except Exception as exc:
            report["steps"].append({"step": "gate_parse", "rc": 1, "err": repr(exc)[:200]})

    # 2 自证（任何档位都跑；失败不静默）
    selftests = []
    for name, script in SELFTESTS:
        r = _run_py(script, "--selftest")
        selftests.append({"name": name, "rc": r["rc"],
                          "tail": r["out"].strip().splitlines()[-1] if r["out"].strip() else ""})
    report["selftests"] = selftests

    # 3 决策收束（只分类，不执行）
    dr = _run_py("scripts/decision_scope.py", "--json", limit=400000)
    if dr["rc"] == 0:
        try:
            dec = extract_json(dr["out"])
            report["decision"] = (dec or {}).get("summary")
        except Exception:
            pass

    # 4 拓扑统计
    tr = _run_py("scripts/cognition_topology.py", "--stats", limit=400000)
    if tr["rc"] == 0:
        try:
            report["topology"] = extract_json(tr["out"])
        except Exception:
            pass

    # 5 机械审视（候选，不是结论）
    report["review_candidates"] = mechanical_review(STATE)
    report["semantic_review"] = "NOT_PERFORMED：纯脚本不宣称语义证伪；由人/AI 异步补做。"
    # 5b. 认知挖掘接入（R465 螺旋自动化挖掘）：mine→优先级→govern 回流。
    #     挖掘是螺旋闭环核心活动，非独立手动；observe 只读呈现，govern/repair 回流落盘。
    report["cognition_mining"] = cognition_mining(STATE, write=(profile in ("govern", "repair")))
    # 5c. 内化深度＋回流消费（R465 元机制制度化）：吸收 absorption_depth＋reflow_guard
    #     入螺旋自动环，使「深度内化＋回流」两腿真被机制消费（脱死骨架·每轮可观测）。
    report["cognition_internalization"] = cognition_internalization(STATE)

    # 5d. 存量处置链消费（R466）：假闭环检测——观测越线而无处置＝M-225「只报数不闭环」。
    #     同 5b/5c 模式：使「越线被看见⇒必落处置出口（吸收/搬运/收据/放弃）」每轮在螺旋可观测。
    report["disposition_chain"] = disposition_chain_scan(STATE)

    # 6 授权档动作
    # R231 独立审视：external_actions 必须在 report_write 之前赋值，
    # 否则 govern 落盘的报告缺该字段——stdout 声称 NONE 而证据里没有，
    # 属"自证与证据不对齐"（R230 第八节同类：声明须有落盘凭据）。
    report["external_actions"] = "NONE：不发包/不提PR/不改宿主profile/不合并冲突判据"
    report["authorized_actions"] = []
    if profile in ("govern", "repair"):
        if action_allowed(auth, profile, "derived_rebuild") and with_regression:
            for s in ("scripts/negderived.py", "scripts/specimens.py"):
                args = ("--scan",) if "negderived" in s else ("--run",)
                r = _run_py(s, *args)
                report["authorized_actions"].append({"action": "derived_rebuild", "script": s, "rc": r["rc"]})
        if action_allowed(auth, profile, "review_carrier_mark"):
            try:
                sys.path.insert(0, str(ENG / "scripts"))
                import hook_adapter as H
                st = H._round_state(Path(project or ENG), "mark_review", kind="ledger")
                report["authorized_actions"].append({"action": "review_carrier_mark",
                                                     "turns": st.get("turns")})
            except Exception as exc:
                report["authorized_actions"].append({"action": "review_carrier_mark",
                                                     "error": repr(exc)[:200]})
        if action_allowed(auth, profile, "report_write"):
            REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            report["authorized_actions"].append({"action": "report_write", "path": str(REPORT)})
    else:
        report["authorized_actions"].append({"action": "none", "why": "observe 只读"})

    return report


# ---------- 调度样例（无第三方依赖） ----------

def emit_schedule(kind):
    # PORT（可移植律）：调度样例不得内嵌本机绝对路径——否则非安装者机器不可用。
    # 三种样例一律只给占位符（$ROOT/$PY 或 %ROOT%/%PY%），由安装者填本机值。
    # 去掉模块级 py/s 插值的结构上可能，使绝对路径在 emit 阶段无法产生。
    if kind == "cron":
        # POSIX crontab 不认 Windows 路径：给可移植模板，由安装者填本机路径。
        return ("# 每工作日 09:00；observe 只读，govern 需人工改命令\n"
                "# PY=/usr/bin/python3  ROOT=/absolute/path/to/software-engineering-cognition\n"
                "0 9 * * 1-5 cd \"$ROOT\" && \"$PY\" \"$ROOT/scripts/spiral_run.py\" "
                "--run --profile observe >> spiral.log 2>&1\n"
                "# 安装者先把 PY/ROOT 设为本机值（见上），再启用该行")
    if kind == "windows":
        # schtasks /TR 存字面量；%PY%/%ROOT% 由安装者在 cmd 先 set 并由 cmd 展开。
        # --emit-schedule 自身不含任何本机绝对路径（对齐 cron）。
        return ("rem 每工作日 09:00；observe 只读，govern 需人工改命令\n"
                "rem 先 set PY=<本机python.exe绝对路径> && set ROOT=<插件根目录>\n"
                "schtasks /Create /TN \"CognitionSpiralObserve\" "
                "/TR \"\\\"%PY%\\\" \\\"%ROOT%\\scripts\\spiral_run.py\\\" --run --profile observe\" "
                "/SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 09:00 /F")
    if kind == "github":
        return ("jobs:\n  cognition-spiral:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "      - uses: actions/setup-python@v5\n        with: {python-version: '3.11'}\n"
                "      - run: python scripts/spiral_run.py --run --profile observe\n"
                "      # govern/repair 不放进无人值守 CI：见 spiral-authorization.json")
    raise ValueError(kind)


def _selftest():
    checks = []

    def rep(c, n, d=""):
        checks.append(bool(c))
        print(("PASS" if c else "FAIL"), n, ("| " + d) if d else "")

    auth = json.loads(AUTH.read_text(encoding="utf-8"))
    ok, _ = authorize_profile(auth, "observe")
    rep(ok, "S1 observe 默认授权")
    da = default_authorization()
    rep(authorize_profile(da, "observe")[0] and not authorize_profile(da, "govern")[0]
        and not authorize_profile(da, "repair")[0], "S1b 全新安装只读可用/其余拒绝")
    ok2, _ = authorize_profile(auth, "govern")
    rep(ok2, "S2 govern 显式授权")
    ok3, why3 = authorize_profile(auth, "repair")
    rep(not ok3 and "未授权" in why3, "S3 repair 默认 fail-closed", why3)
    ok4, why4 = authorize_profile(dict(auth, revoked=True), "observe")
    rep(not ok4, "S4 撤销后全档拒绝", why4)
    ok5, _ = authorize_profile(dict(auth, external_actions={"allowed": True}), "observe")
    rep(not ok5, "S5 允许外部动作的授权文件被拒")
    rep(extract_json("noise " + json.dumps({"a": 1}) + " trailing") == {"a": 1},
        "S6a 结构化输出带前后缀可解析")
    rep(extract_json("noise no json") is None, "S6b 无JSON不假装解析成功")
    ng = normalize_gate({"ok": True, "errors": [], "warnings": [{"m": "w"}], "exit_code": 0})
    rep(ng["status"] == "PASS" and ng["n_warn"] == 1 and len(ng["warns"]) == 1,
        "S6c gate两口径归一", str((ng["status"], ng["n_warn"])))
    d = warn_set_diff([{"m": "a"}, {"m": "b"}], [{"m": "b"}, {"m": "c"}])
    rep(d["added"] == ["a"] and d["removed"] == ["c"], "S6 WARN 集合差集非计数", str(d))
    rep("0 9 * * 1-5" in emit_schedule("cron"), "S7 cron 样例可生成")
    rep("schtasks" in emit_schedule("windows"), "S8 Windows 样例可生成")
    rep("govern/repair" in emit_schedule("github"), "S9 CI 样例明示不越权")
    # S10 只查真实 import 语句：文档字符串里出现 WorkBuddy 是说明，不是依赖。
    src = Path(__file__).read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", src, re.M)
    forbidden = tuple(m.lower().startswith(("openai", "anthropic", "workbuddy"))
                      for m in imports)
    rep(not any(forbidden), "S10 运行体不依赖 AI/WorkBuddy SDK", str(imports[:12]))
    targets = re.findall(r'_run_py\(\s*["\'](scripts/[^"\']+)', src)
    rep(bool(targets) and all((ENG / x).exists() for x in targets),
        "S10b subprocess 目标全为本地脚本", str(targets))
    # R231 可选 AI 语义审视自证
    off = ai_review_config(json.loads(AUTH.read_text(encoding="utf-8")))
    rep(off["enabled"] is False, "S11 AI审视默认关闭（L0 基线不受影响）", str(off["enabled"]))
    on = ai_review_config({"ai_review": {"enabled": True, "provider": "external",
                                          "authorized_by": "user:test"}})
    rep(on["enabled"] is True, "S12 三要素齐才启用", str(on["enabled"]))
    half = ai_review_config({"ai_review": {"enabled": True, "provider": "external"}})
    rep(half["enabled"] is False, "S13 缺 authorized_by 不得启用")
    cands = [{"id": "X1", "level": "warn", "claim": "c", "evidence": "e", "action": "a"}]
    req = emit_review_request(cands, {"ai_review": {"enabled": True, "provider": "p",
                                                      "authorized_by": "u"}})
    rep(req["ai_review_enabled"] and len(req["items"]) == 1
        and "response_schema" in req, "S14 审视请求载荷含候选与回填schema")
    auth_on = {"ai_review": {"enabled": True, "provider": "p", "authorized_by": "u"}}
    good = {"schema": "cognition-review-result-1", "reviews": [
        {"id": "X1", "verdict": "TRUE", "reason": "r", "evidence": "e", "reviewer": "ai:p"}]}
    acc, rej, why = apply_review_result(auth_on, cands, good)
    rep(len(acc) == 1 and not rej and why is None, "S15 带凭据回填被采纳")
    bad = {"schema": "cognition-review-result-1", "reviews": [
        {"id": "X1", "verdict": "FALSE", "reason": "r", "evidence": "", "reviewer": "ai:p"}]}
    acc2, rej2, _ = apply_review_result(auth_on, cands, bad)
    rep(not acc2 and len(rej2) == 1, "S16 无凭据回填被拒（fail-closed）")
    acc3, rej3, _ = apply_review_result(auth_on, cands, {
        "schema": "cognition-review-result-1", "reviews": [
            {"id": "X1", "verdict": "UNCERTAIN", "reason": "r", "evidence": "e", "reviewer": "ai:p"}]})
    rep(not acc3 and len(rej3) == 1, "S17 UNCERTAIN 不判绿（保留候选）")
    acc4, _, why4 = apply_review_result(off, cands, good)
    rep(not acc4 and "未启用" in why4, "S18 未配置AI时回填一律拒绝")
    # R231 编辑事务律自证（元认知固化：声明须落成可复判信号，不靠口头）
    import negderived as _ndtest
    _orig = _ndtest.audit
    try:
        _ndtest.audit = lambda: {"stale": True, "doc_hash": "old000000000", "cur": "new000000000"}
        _c = mechanical_review(STATE)
        rep(any(x["id"] == "RV-M8" for x in _c), "S19 源未收敛报RV-M8（消费层可见）")
        _ndtest.audit = lambda: {"stale": False, "doc_hash": "same00000000", "cur": "same00000000"}
        _c2 = mechanical_review(STATE)
        rep(not any(x["id"] == "RV-M8" for x in _c2), "S20 源已收敛不误报RV-M8")
    finally:
        _ndtest.audit = _orig
    # S21（R234 可移植律）：三种调度样例不得内嵌本机绝对路径。
    _sched = {k: emit_schedule(k) for k in ("cron", "windows", "github")}
    _host_abs = re.compile(r"[A-Za-z]:[\\/]|/Users/|/home/[A-Za-z_]")
    rep(all(not _host_abs.search(v) for v in _sched.values()) and "%ROOT%" in _sched["windows"]
        and "$ROOT" in _sched["cron"], "S21 三调度样例无本机绝对路径",
        str({k: len(_host_abs.findall(v)) for k, v in _sched.items()}))
    # S22（R234 拓扑语义证伪）：真实派生图若含强语义边，RV-T1 应入候选供 L1 审视。
    _tp = STATE / "archive" / ".cognition-topology.json"
    if _tp.exists():
        import cognition_topology as _CTselft
        _gs = json.loads(_tp.read_text(encoding="utf-8"))
        _strong = _CTselft.semantic_edge_candidates(_gs, STATE)
        _allc = mechanical_review(STATE)
        rep(all(any(x["id"] == s["id"] for x in _allc) for s in _strong)
            if _strong else True,
            "S22 强语义边RV-T1接入候选", "strong=%d" % len(_strong))
    # S23（R384 执行根判例）：有可达回执时所有子进程必须与状态同源；否则回落 ENG。
    # 负例判别力由 STATE_BASIS != receipt 时 EXEC==ENG 保证（不恒等于 STATE）。
    rep(bool(targets) and all((EXEC / x).exists() for x in targets)
        and (STATE_BASIS != "receipt" or EXEC == STATE),
        "S23 执行根与状态同源（安装点不读 ENG 版模块）",
        "basis=%s exec=%s" % (STATE_BASIS, EXEC))
    # R465 螺旋自动化挖掘接入（判别案）
    _pm = _prioritize_mining([
        {"id": "A", "role": "leaf", "level": "MECHANISM", "support": 1},
        {"id": "B", "role": "key", "level": "META_MECHANISM", "support": 3},
        {"id": "C", "role": "key", "level": "META_MECHANISM", "support": 5},
        {"id": "D", "role": "leaf", "level": "MECHANISM", "support": 9},
    ])
    rep([c["id"] for c in _pm] == ["C", "B"],
        "S24 挖掘优先级：关键节点 support 降序·leaf 排除（D support9 不入）")
    rep(_prioritize_mining([]) == [] and _prioritize_mining(None) == [],
        "S25 空挖掘无误报")
    _m = cognition_mining(STATE, write=False)
    rep(isinstance(_m, dict) and "ok" in _m and _m.get("written") is False,
        "S26 挖掘 observe 只读·形状正确·不回流")
    # R465 元机制制度化：内化深度＋回流消费（判别案）
    _ci = cognition_internalization(STATE)
    rep(isinstance(_ci, dict) and "absorption" in _ci and "reflow" in _ci,
        "S27 内化消费返回形状（absorption＋reflow 两腿齐）")
    _rf = _ci.get("reflow") or {}
    rep(_rf.get("ok") is False
        or (_rf.get("reflowed", 0) + _rf.get("weak", 0) + _rf.get("missing", 0)
            == _rf.get("total", -1)),
        "S28 回流分档和等于总数（ok 时 reflowed+weak+missing==total）")
    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def main():
    ap = argparse.ArgumentParser(description="认知螺旋授权触发器（无 AI 依赖）")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--profile", choices=("observe", "govern", "repair"), default="observe")
    ap.add_argument("--project", help="检视载体所在工作区根（缺省 skill 根）")
    ap.add_argument("--with-regression", action="store_true", help="govern 档才生效：重扫 negderived+specimens")
    ap.add_argument("--mechanism"), ap.add_argument("--revert")
    ap.add_argument("--emit-schedule", choices=("cron", "windows", "github"))
    ap.add_argument("--emit-review-request", action="store_true",
                    help="导出语义审视请求载荷（候选+判据+证据指针），供外部AI/人消费；不调用任何AI")
    ap.add_argument("--apply-review", metavar="JSON_FILE",
                    help="消费外部AI/人回填的审视裁定（须带凭据），校验后合并进报告")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()
    if a.emit_schedule:
        print(emit_schedule(a.emit_schedule))
        return 0
    auth = json.loads(AUTH.read_text(encoding="utf-8")) if AUTH.exists() else default_authorization()
    if a.emit_review_request:
        req = emit_review_request(mechanical_review(STATE), auth)
        print(json.dumps(req, ensure_ascii=False, indent=2))
        return 0
    if a.apply_review:
        try:
            filled = json.loads(Path(a.apply_review).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print("回填文件不可解析：%s" % exc)
            return 2
        # 候选真相源＝当前机械审视结果，不信任回填文件里自带的候选列表。
        accepted, rejected, why = apply_review_result(auth, mechanical_review(STATE), filled)
        out = {"ai_review": ai_review_config(auth), "accepted": accepted,
               "rejected": rejected, "why": why}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        # R232 独立审视(c)：拒绝必须反映在退出码。原 `0 if not rejected else 3`
        # 在「未启用/schema错」时 rejected 为空 → exit=0，自动化按码判绿＝假成功。
        # fail-closed：why 非空即拒绝（非0）；有条目被拒也非0；只有全采纳才0。
        if why is not None or rejected:
            return 3
        return 0
    if not a.run:
        ap.print_help()
        return 0
    auth = json.loads(AUTH.read_text(encoding="utf-8")) if AUTH.exists() else default_authorization()
    rep = run_spiral(auth, a.profile, a.project, a.with_regression, a.mechanism, a.revert)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print("螺旋体检 profile=%s ok=%s" % (rep.get("profile"), rep.get("ok")))
        if not rep.get("ok"):
            print("拒绝原因：%s" % rep.get("reason"))
        else:
            print("门禁：%s" % rep.get("gate"))
            print("WARN 集合：+%d / -%d" % (rep.get("warn_diff", {}).get("n_added", 0),
                                            rep.get("warn_diff", {}).get("n_removed", 0)))
            print("自证：%s" % ", ".join("%s=%s" % (s["name"], s["rc"]) for s in rep.get("selftests", [])))
            print("决策：%s" % rep.get("decision"))
            print("审视候选 %d 条（语义审视 %s）" %
                  (len(rep.get("review_candidates", [])), rep.get("semantic_review")))
            _cm = rep.get("cognition_mining") or {}
            print("认知挖掘：%s（候选 %d·关键 %d·决策 %d·%s）" %
                  ("已回流" if _cm.get("written") else "只读呈现",
                   _cm.get("n_items", 0), _cm.get("n_key", 0), _cm.get("n_decision", 0),
                   "ok" if _cm.get("ok") else "异常:%s" % _cm.get("error", "")))
            _ci = rep.get("cognition_internalization") or {}
            _ab = _ci.get("absorption") or {}
            _rf = _ci.get("reflow") or {}
            print("内化：stage1=%s/stage2=%s/stage3=%s·卡住=%s ｜ 回流：已回流=%s·弱=%s·缺=%s(覆盖%s%%)" %
                  ((_ab.get("stage_counts") or {}).get("1", "?"),
                   (_ab.get("stage_counts") or {}).get("2", "?"),
                   (_ab.get("stage_counts") or {}).get("3", "?"),
                   _ab.get("stuck_warn", "?"),
                   _rf.get("reflowed", "?"), _rf.get("weak", "?"), _rf.get("missing", "?"),
                   _rf.get("coverage", "?")))
            print("授权动作：%s" % rep.get("authorized_actions"))
            print("外部动作：%s" % rep.get("external_actions"))
    return 0 if rep.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
