#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""software-engineering-cognition 生命周期钩子适配器（纯标准库）。

设计红线（继承 SKILL.md 的诚实性约束）：
- 只做 MACHINE 级：机械检出五类字段齐全、轮次节奏、上下文注入、append-only trace；
  绝不替人判"归并是否正确/消融是否成立/回流是否真改对"（那是 MANUAL/META，须人工 JR 裁定）。
- fail-open：任何异常都写 continue=true，绝不因钩子故障阻断对话。
  R33 加固：fail-open 的判据量是「宿主超时前 stdout 已有合法输出」（端到端），
  不是「子进程超时 25s」（局部）。加硬看门狗在 DEADLINE 内强制写出并退出，
  覆盖 stdin 阻塞、慢盘 I/O、网络同步盘、子进程挂起等一切路径。
- 不写认知台账（audit-log / growth-ledger / contradictions / joint-reviews），
  那些必须由召唤 skill 的人工/模型流程 append；本脚本只写独立的 hook-trace.jsonl。

stdin 接收 CodeBuddy/WorkBuddy 事件 JSON，stdout 返回：
  {"continue": true, "hookSpecificOutput": {"hookEventName": ..., "additionalContext": ...}}
Stop 事件在"本轮有产物变更却未登记认知"时，自限一次 request，请求补登记。
"""
import io
import json
import os
import re
import sys
import threading
from datetime import datetime
from pathlib import Path

# R33 端到端 fail-open：宿主最短超时是 15s（Pre/Post/Stop），30s（Session/UserPrompt）。
# 看门狗须显著短于最短宿主超时，且不能被慢盘/阻塞 stdin 拖住。
DEADLINE = 8.0
_EMIT_LOCK = threading.Lock()
_EMITTED = [False]
_WATCHDOG = [None]


def _arm_watchdog():
    """硬看门狗：DEADLINE 内未输出则强制写 continue=true 并结束进程。

    覆盖 stdio 阻塞 / 网络盘 I/O / 子进程挂起 / 任意未捕获阻塞。
    用 os._exit 而非 sys.exit：后者可能被阻塞的主线程卡住或被 finally 拦截。

    R36 溯源修正（同类边界复发）：原实现用 `with _EMIT_LOCK` 与主输出共用同一把锁。
    实测主线程持锁阻塞时看门狗输出为空，且 daemon 线程卡在 stdout 锁触发
    `Fatal Python error: _enter_buffered_busy`——**守卫依赖被守卫对象**，正是
    M1「判据量对齐」在同步原语维度的复发。改为：
      ① 先原子置位 _EMITTED（GIL 下赋值原子），不抢锁；
      ② 用 os.write(1, ...) 直写 fd 1，绕开 Python stdout 缓冲/锁；
      ③ 随即 os._exit(0)，不留 daemon 线程参与解释器 shutdown。
    代价：若主线程已持锁且正在写半个 JSON，可能拼接出非法输出——
    这是比"完全无输出"更小的失败面，并已登记为 MANUAL 边界待宿主实测。
    """
    def _fire():
        if _EMITTED[0]:
            return
        _EMITTED[0] = True
        payload = {"continue": True, "hookSpecificOutput": {
            "hookEventName": "WATCHDOG",
            "additionalContext": "[认知钩子·看门狗] 端到端超时保护触发，已 fail-open 放行。",
        }}
        try:
            os.write(1, (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        except Exception:
            pass
        os._exit(0)

    t = threading.Timer(DEADLINE, _fire)
    t.daemon = True
    t.start()
    _WATCHDOG[0] = t


PLUGIN = Path(__file__).resolve().parent.parent
GATE = PLUGIN / "scripts" / "cognition_gate.py"
LEDGER = PLUGIN / "references" / "growth-ledger.md"
AUDIT = PLUGIN / "references" / "audit-log.md"
JR = PLUGIN / "references" / "joint-reviews.md"


def _out(ctx=None, event="", request=False, reason=""):
    """统一出口：默认 continue；request 仅在 Stop 自限触发。

    幂等：看门狗可能已先写出 fail-open；任何后续输出不得重复写 stdout
    （协议只允许一个 JSON），但可继续 trace 记录。
    """
    with _EMIT_LOCK:
        if _EMITTED[0]:
            return
        _EMITTED[0] = True
        if request:
            payload = {"decision": "block", "reason": reason}
        else:
            payload = {"continue": True}
            if ctx:
                payload["hookSpecificOutput"] = {
                    "hookEventName": event,
                    "additionalContext": ctx,
                }
        try:
            sys.stdout.write(json.dumps(payload, ensure_ascii=False))
        except Exception:
            sys.stdout.write('{"continue": true}')
        sys.stdout.flush()
    t = _WATCHDOG[0]
    if t is not None:
        t.cancel()


def _project(data):
    for key in ("cwd", "project_dir", "workspace"):
        v = data.get(key)
        if v and Path(str(v)).is_dir():
            return Path(str(v))
    env = os.environ.get("CODEBUDDY_PROJECT_DIR") or os.environ.get("WORKBUDDY_PROJECT_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    return Path(os.getcwd())


GOV_PATH_TOKENS = ("/scripts/", "/references/", "/archive/", "state.json", "cognition-")


def _is_governance_write(fp):
    """治理自身写入识别（R50）：治理动作不得再触发治理提醒（自激第③环）。"""
    s = str(fp).replace("\\", "/").lower()
    return any(t in s for t in GOV_PATH_TOKENS)


def _trace_dir(project):
    d = project / ".workbuddy"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    return d


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _append_trace(project, event, detail="", delivered=None, ctx_len=0, gov=None):
    """写触发/送达 trace。

    delivered 语义（A2 三层对账）：
    - 具名事件（UserPromptSubmit/PostToolUse/Stop…）= 触发层，不写 delivered。
    - DELIVERED 事件 = 宿主 stdout 已写出 additionalContext 的可观测证据，
      写 delivered=true 与 ctx_len。它证明"发出"，不等于"模型消费"——消费层仍不可直接观测。
    只加字段，不改注入逻辑与 continue 语义（fail-open 不变）。
    """
    d = _trace_dir(project)
    if d is None:
        return
    rec = {"t": _now(), "event": event, "detail": str(detail)[:200], "pid": os.getpid()}
    if gov is not None:
        rec["gov"] = bool(gov)
    if delivered is not None:
        rec["delivered"] = bool(delivered)
        rec["ctx_len"] = int(ctx_len)
    try:
        with io.open(d / "cognition-hook-trace.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _trace_delivery(project, event, ctx):
    """在 _out 写出 additionalContext 之后调用，落一条送达证据。"""
    if ctx:
        _append_trace(project, "DELIVERED", event, delivered=True, ctx_len=len(str(ctx)))


def _round_state(project, op, gate_status=None, kind=None):
    """轮次/自限状态，独立 JSON，不进认知台账（R50 静默检视标记载体）。"""
    d = _trace_dir(project)
    if d is None:
        return {}
    p = d / "cognition-hook-state.json"
    state = {}
    try:
        if p.exists():
            state = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        state = {}
    if op == "bump":
        state["turns"] = int(state.get("turns", 0)) + 1
        state["last_prompt"] = _now()
    elif op == "peek":
        pass  # R33：只读，不写盘（输出优先纪律）
    elif op == "mark_stop":
        state["last_stop_nudge"] = _now()
    elif op == "mark_gate_nudge":
        state["last_gate_nudge"] = {"key": str(kind or ""), "t": _now(),
                                    "turn": int(state.get("turns", 0))}
    elif op == "mark_silent":
        turn = int(state.get("turns", 0))
        prev = state.get("last_silent_check") or {}
        if int(prev.get("turn", -1)) != turn:  # 同轮幂等
            state["last_silent_check"] = {
                "t": _now(), "turn": turn,
                "gate_status": str(gate_status or "未测"),
                "reason": "no_new_evidence", "scope": "cognition-core",
            }
    elif op == "mark_injected":
        # R58 注入侧根治：记录本次注入时的有效轮次，作为下次静默判据的基线。
        state["last_injected_effective"] = int(state.get("effective_turns", 0))
    elif op == "mark_post_ctx":
        state["post_ctx_turn"] = int(state.get("turns", 0))
    elif op == "mark_review":
        state["last_review"] = {
            "t": _now(), "turn": int(state.get("turns", 0)),
            "kind": str(kind or "ledger"),
        }
    if op != "peek":
        try:
            p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return state


def _resolve_state():
    """(状态根, 依据) —— 唯一解析入口；判据在 paths.state_root，不在此另立一份。

    R245：R244 在 hook 里自建了一份「回执 source_root + 有状态」判据，
    而 gap_probe/harvest 仍在各自的 `__file__` 父目录上读状态——同一个物理量
    两处实现，正是 M-05 复述漂移的形态。现统一由 paths.state_root 回答。
    """
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import paths as _paths
        return _paths.state_root(PLUGIN)
    except Exception:
        return PLUGIN, "self"


def _state_root():
    return _resolve_state()[0]


def _install_key():
    """安装点标识：回执 artifact 前 8 位；无回执则 no-receipt。"""
    try:
        rec = json.loads((PLUGIN / ".install-receipt.json").read_text(encoding="utf-8"))
        return str(rec.get("artifact_hash") or "")[:8] or "no-hash"
    except Exception:
        return "no-receipt"


def _project_state(project):
    """当前工作项目是否接入认知状态（与插件引擎健康**不是同一量**）。

    `自检` 回答的是"插件引擎在这个源状态下的裁定"；`本项目` 回答的是
    "这次工作的目录有没有认知状态"。两者在自宿形态下重合，在镜像/客户项目里
    不重合——合成一个读数会让用户以为"引擎 PASS ⇒ 本项目也接入了"。
    """
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import bootstrap as _bs
        st = _bs.status(str(project))
        return {"initialized": "已接入", "legacy": "历史态",
                "uninitialized": "未接入"}.get(st.get("state"), str(st.get("state")))
    except Exception:
        return "不可判"


def _gate_probe(project):
    """读门禁裁定收据 + 校源哈希；**不 shell 出去**。

    R170 根因修复。原实现 `subprocess(GATE, timeout=6)` 跑一个实测 11~128 s 的门禁：
    **预算 6 s 小于对象 ⇒ 判据恒不成立 ⇒ 状态恒 SKIP**。而 SKIP 在注入侧被当作
    `status != "PASS"` 的退守缺口 ⇒ 每轮注入同一句"自检未执行"——
    R102 花一整轮把恒真条件（`effective_turns>0`）换成"当轮真实缺口"，
    新条件的输入却结构上永不为 PASS，**等于把恒真换了个变量名**（A0 第 7 例）。

    现在物理量换成「当前源码状态下的裁定」：收据 + 内容哈希比对，四态
    PASS / FAIL / STALE / MISSING，每种都携带"当轮才成立"的信息；
    哈希实测冷 315 ms、热 76 ms，远在预算内，且不再付进程启动成本。
    严格性 PASS < STALE < MISSING < FAIL：旧 PASS 绝不沿用到新源。
    """
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import paths as _paths
        import verdict as _vd
        root, basis = _resolve_state()
        if not _paths.has_state(root):
            # 无可检状态（纯安装点/未初始化的分发包）：自检没有对象。
            # 报 INSTALLED 而不是 MISSING——「不可检」不是「从未跑过」，
            # 提示用户跑门禁只会得到 rc=2，属不可执行建议。
            return ("INSTALLED",
                    "无可检状态（依据=%s）：自检与台账在源仓，本位置不可自检" % basis,
                    "installed@" + _install_key())
        st, why, key = _vd.probe(str(root))
        return st, why, key
    except Exception as e:  # noqa: BLE001
        return "MISSING", "裁定收据不可读：" + str(e)[:80], "unreadable"


def _ledger_status():
    """读**最新条目标题轮次**，仅作提示（R50 真值走治理账本）。

    R100 根因修复：旧实现取「全文最后一个 R\\d+ token」，而台账正文会交叉
    引用旧轮次（R97/R98/R2）与 MANUAL 项，造成 L=R97/A=R2 假状态——
    判据量错位（M-05 复述回权威源 + AΩ「声明≠执行」）。
    新实现只读 `^## R<n>` 标题并取数值最大者；JR 同理取 `^## R<n>/JR-<m>`。
    标题缺失时返回 "?"，不以正文 token 兜底（fail-closed，不伪造状态）。
    """
    out = []
    here = str(Path(__file__).resolve().parent)
    try:
        sys.path.insert(0, here)
        import ledger_paths as _lp
    except Exception:
        _lp = None
    state_root = _state_root()
    # R245：标题解析只能在 ledger_paths.latest_titles 一处（R244 的
    # JR 正则只修了本文件，gap_probe 仍读到 JR-77——同一文件两个读数）。
    ttl = None
    if _lp is not None:
        try:
            ttl = _lp.latest_titles(state_root)
        except Exception:
            ttl = None
    if ttl is not None:
        for name, pre in (("L", "R"), ("A", "R"), ("JR", "JR-")):
            n = ttl.get(name)
            out.append(name + "=" + (str(pre) + str(n) if n is not None else "?"))
        return " ".join(out)
    return "L=? A=? JR=?"


def _session_start(project, data):
    status, gate_why, _gkey = _gate_probe(project)
    # R102：会话首轮刷新缺口文件（不每轮跑子进程，R33 合规）。
    # 缺口驱动注入替代常量清单；无缺口则后续轮静默。
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import gap_probe as _gp
        _d = _gp.probe(str(project), str(PLUGIN))
        (project / ".workbuddy" / "cognition-gaps.json").write_text(
            json.dumps(_d, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass  # fail-open：缺口文件缺失时 hook 退守 gate 状态判据
    _note = "" if status != "INSTALLED" else "（无可检状态，自检在源仓）"
    ctx = (
        "[认知钩子·会话级] 认知插件已自动就位（被动文档，本钩子负责触发）。"
        "引擎=" + status + _note + "；本项目=" + _project_state(project)
        + "；台账=" + _ledger_status() + "。"
        "召唤 software-engineering-cognition 的起手三动作："
        "①读 SKILL.md 的 M1–M7 + 五类定义；"
        "②判定本轮触发 N新增/M归并/D消融/C修正/R失败回流 哪几类（无也显式记）；"
        "③收尾前 append 台账并跑 cognition_gate.py。"
        "人工裁定项（归并/消融/回流对错）脚本不判，须 JR 三问。"
    )
    _out(ctx=ctx, event="SessionStart")
    _trace_delivery(project, "SessionStart", ctx)


# R102：防角色塌缩四类自检句从「每轮恒注入」改为「G7 缺口触发时按需注入」。
# 常量保留于此供 RC 体检位与 gap_probe#G7 引用，但不再进每轮 context。
ROLE_GUARD_CHECKS = "防角色塌缩：清单≠不变量、声明≠执行、自证≠独立校验、局部≠全域"


def _read_json_file(p):
    """R102：轻量 JSON 读取（缺口探针产物），不存在/损坏返回空 dict。"""
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def injection_decision(turns, effective_turns, status, gaps=None):
    """R102 注入判据：从「历史累积量」改为「当轮真实缺口」（A0 信息差律）。

    旧判据 `effective_turns>0` 只要有效轮次>0 就恒真 → 每轮注入同一套清单，
    这是他律堆积的机械根因：恒真条件不携带任何当轮差异信息。
    新判据以 gap_probe 产出的权威源缺口为准：
    - gaps 非空        → gap   （注入具体缺口项，不注入常量清单）
    - gaps 空且状态非PASS → gap （退守：gate 异常本身是缺口）
    - gaps 空且状态PASS  → silent（合法静默，不注入）
    返回 (level, reason)；调用方据 level 决定是否把 ctx 交给 _out。
    """
    gaps = gaps or []
    if gaps:
        return "gap", "n_gaps=%d" % len(gaps)
    # INSTALLED = 安装点无可检对象（引擎/状态分离）。它是**声明的不可检**，
    # 不是缺口：提示"去跑门禁"在安装点只会得到 rc=2，属不可执行建议。
    if status not in ("PASS", "INSTALLED"):
        return "gap", "gate=" + str(status)
    return "silent", "turn=%s/effective=%s/%s/no-gap" % (turns, effective_turns, status)


def _user_prompt(project, data):
    # R33 输出优先：所有写盘（bump/trace）一律放到 _out 之后。
    # 宿主拿不到 stdout 才是阻断根因；trace 是诊断副产物，不得抢在主输出前。
    state = _round_state(project, "peek")
    n = int(state.get("turns", 0)) + 1
    # R33：不再每轮跑子进程；只读 SessionStart 缓存。慢盘上 subprocess 启动
    # 或 gate 自检是 30s 超时最常见来源，且自检结果在会话内不会逐轮变化。
    status, gate_why, gate_key = _gate_probe(project)
    # R58：有效轮次只由真实认知增量推进（Stop 产物变更 / 五类登记），
    # 发言轮次 turns 仅用于定位，不再驱动注入。
    effective = int(state.get("effective_turns", 0))
    # R102：读缺口探针产物（轻量 JSON，不跑子进程，R33 合规）。
    gaps_doc = _read_json_file(_trace_dir(project) / "cognition-gaps.json") if _trace_dir(project) else {}
    gaps = gaps_doc.get("gaps", []) if isinstance(gaps_doc, dict) else []
    level, reason = injection_decision(n, effective, status, gaps)
    # R170：门禁侧缺口只在「状态 key 变化」时注入一次。
    # 不变量：每次注入必须携带一个**当轮才成立**的增量。PASS 之外的三种门禁状态
    # （FAIL/STALE/MISSING）在轮次之间通常零变化，若不按 key 去重，
    # `status != "PASS"` 就又变回恒真条件——那正是本论要消灭的形态。
    gate_gap_only = (level == "gap" and not gaps
                     and str(reason).startswith("gate="))
    if gate_gap_only:
        prev = str((state.get("last_gate_nudge") or {}).get("key") or "")
        if prev == gate_key:
            _out(event="UserPromptSubmit")
            _round_state(project, "bump")
            _trace_delivery(project, "UserPromptSubmit", "silent:same_gate=" + gate_key)
            _append_trace(project, "UserPromptSubmit", "turn#" + str(n) + " silent(gate key unchanged)")
            return
    if level == "silent":
        # 合法静默：continue=true 但不带 additionalContext，不破坏 hook JSON 契约。
        _out(event="UserPromptSubmit")
        _round_state(project, "bump")
        _trace_delivery(project, "UserPromptSubmit", "silent:" + reason)
        _append_trace(project, "UserPromptSubmit", "turn#" + str(n) + " silent")
        return
    jr_note = " 本轮达 3 轮节点：做一次 JR 三问。" if effective % 3 == 0 else ""
    # R102：注入内容＝当轮真实缺口项，不再是每轮重放的硬编码清单。
    # 缺口消失即静默（上方 silent 分支），这是 AΩ「外部纠正频率下降」的机械载体。
    parts = ["[认知钩子·缺口驱动] 第 %d 轮（有效 %d）；引擎 %s（%s）；检出 %d 项：" %
             (n, effective, status, str(gate_why)[:60], len(gaps))]
    for g in gaps:
        if not isinstance(g, dict):
            continue
        parts.append("[%s] %s → %s；" % (
            g.get("id", "?"), str(g.get("evidence", ""))[:60],
            str(g.get("action", ""))[:50]))
    if gate_gap_only:
        # 门禁自身就是缺口时，必须说「下一步做什么」，不能沿用"无缺口即静默"那句
        # ——那会读成"没有事要做"，而事实是本轮裁定不可信。
        # R245：门禁必须跑在**状态根**上；在别的目录跑只会得到 rc=2。
        parts.append("本次唯一缺口是引擎裁定状态本身（%s）。处置：在状态根 %s "
                     "跑一次 scripts/cognition_gate.py 刷新裁定收据；"
                     "同因不重报，状态 key 变了才会再提示。"
                     % (status, _state_root()))
    else:
        parts.append("无缺口时本钩子静默，不再重放清单。")
    parts.append(jr_note)
    ctx = "".join(parts)
    _out(ctx=ctx, event="UserPromptSubmit")
    _round_state(project, "bump")
    if gate_gap_only:
        _round_state(project, "mark_gate_nudge", kind=gate_key)
    _trace_delivery(project, "UserPromptSubmit", ctx)
    _append_trace(project, "UserPromptSubmit", "turn#" + str(n))


def _tool_payload(data):
    """R101：宿主 PostToolUse 字段多候选提取。

    实测 575 条 detail='? '：宿主未给 tool_name/tool_input.file_path，
    导致治理写入识别恒 False、S3 自主成长证据通道无源。这里按
    多候选键 + 嵌套 payload 取 tool 与路径；取不到时从 raw 文本正则兜底。
    只做 MACHINE 级字段提取，不做语义判定。
    """
    def _dig(scope, keys):
        for k in keys:
            v = scope.get(k)
            if v:
                return v
        return None

    scopes = [data]
    if isinstance(data, dict):
        for k in ("payload", "hook", "data", "input", "tool_input"):
            v = data.get(k)
            if isinstance(v, dict):
                scopes.append(v)
    tool, fp = None, None
    for sc in scopes:
        if not isinstance(sc, dict):
            continue
        tool = tool or _dig(sc, ("tool_name", "tool", "name"))
        inp = sc.get("tool_input") or sc.get("input") or sc
        if isinstance(inp, dict):
            fp = fp or _dig(inp, ("file_path", "path", "notebook_path", "file", "target"))
    raw = str(data.get("raw", "")) if isinstance(data, dict) else ""
    if not tool and raw:
        m = re.search(r'"(?:tool_name|tool)"\s*:\s*"([^"]+)"', raw)
        tool = m.group(1) if m else None
    if not fp and raw:
        m = re.search(r'"(?:file_path|path|notebook_path)"\s*:\s*"([^"]+)"', raw)
        fp = m.group(1) if m else None
    return str(tool or "?"), str(fp or "")


def _post_tool(project, data):
    tool, fp = _tool_payload(data)
    detail = tool + " " + str(fp)[:120]
    gov = _is_governance_write(fp)
    _append_trace(project, "PostToolUse", detail, gov=gov)
    # R50：治理自身写入不再注入治理提醒（切断自激第③环）；同轮节流只注入一次。
    if gov or not str(fp).endswith((".docx", ".md", ".py", ".json")):
        _out(event="PostToolUse")
        return
    state = _round_state(project, "peek")
    if int(state.get("post_ctx_turn", -1)) == int(state.get("turns", 0)):
        _out(event="PostToolUse")
        return
    ctx = (
        "[认知钩子·产物变更] 检测到写入 " + str(fp)[-90:] + "。"
        "若这是派生文件（生成物），禁止手改——反馈须回流到产生它的契约/判据层；"
        "若本轮产生了实质改动，收尾登记五类成长。"
    )
    _out(ctx=ctx, event="PostToolUse")
    _round_state(project, "mark_post_ctx")
    _trace_delivery(project, "PostToolUse", ctx)


def _stop(project, data):
    # 读当前 state（不 bump）
    state = {}
    d = _trace_dir(project)
    if d is not None:
        p = d / "cognition-hook-state.json"
        try:
            state = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except Exception:
            state = {}
    _append_trace(project, "Stop", "turn#" + str(state.get("turns", "?")))
    # 自限：同一轮只请求一次，避免死循环
    last = str(state.get("last_stop_nudge", ""))
    today = datetime.now().strftime("%Y-%m-%d")
    if last.startswith(today) and state.get("last_stop_turn") == state.get("turns"):
        _out(event="Stop")
        return
    # 有产物变更（本轮 trace 里有 PostToolUse）且本轮未登记 → 请求补登记
    trace = d / "cognition-hook-trace.jsonl" if d is not None else None
    made_change = False
    try:
        lines = trace.read_text(encoding="utf-8").splitlines()[-200:]
        for line in lines:
            rec = json.loads(line)
            if rec.get("event") == "PostToolUse" and not rec.get("gov"):
                made_change = True
                break
    except Exception:
        pass
    if made_change:
        # R58：有效认知轮次只由真实产物变更推进（发言轮次 turns 不驱动注入）。
        state["effective_turns"] = int(state.get("effective_turns", 0)) + 1
        state["last_stop_nudge"] = _now()
        state["last_stop_turn"] = state.get("turns")
        if d is not None:
            try:
                (d / "cognition-hook-state.json").write_text(
                    json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
        # 非阻断提醒（fail-open）：不拦截对话结束，只注入收尾清单。
        # 认知登记的自觉性由每轮 UserPromptSubmit 上下文 + 此处提醒驱动，
        # 不靠 decision:block——后者在桌面端支持未验证，且有死循环风险。
        ctx = (
            "[认知钩子·收尾提醒] 本轮有产物变更。结束前请确认："
            "①本轮 N/M/D/C/R 五类已显式登记（无成长也记『本轮无』）；"
            "②append growth-ledger.md + audit-log.md；③跑 cognition_gate.py；"
            "④矛盾/失败回流写清产生层落点 + 同一样本复验证据。"
        )
        _out(ctx=ctx, event="Stop")
        _round_state(project, "mark_review", kind="ledger")
        _trace_delivery(project, "Stop", ctx)
        # R101/R210：自主成长候选证据只在机制显式授权时产生。
        # 旧实现无论开关状态都写 AUTONOMOUS_CANDIDATE，于是「机制未启用」仍留下
        # 候选证据，读起来像 S3 有源——这是 mechanism_enabled 在场却未消费。
        # 未授权改记 SUPPRESSED，保留可观测性但不伪造候选。
        if state.get("autonomous_growth_enabled"):
            _append_trace(project, "AUTONOMOUS_CANDIDATE",
                          "source=PostToolUse;gov=False;turn=" + str(state.get("turns", "?")),
                          gov=False)
        else:
            _append_trace(project, "AUTONOMOUS_SUPPRESSED",
                          "reason=mechanism_disabled;turn=" + str(state.get("turns", "?")),
                          gov=False)
        # R102：登记动作发生后刷新缺口，避免下一轮重放已消除的缺口。
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import gap_probe as _gp
            _d = _gp.probe(str(project), str(PLUGIN))
            (project / ".workbuddy" / "cognition-gaps.json").write_text(
                json.dumps(_d, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return
    # R50：本轮无实质产物变更 → 写静默检视标记，不写台账、不注入长文。
    # 输出优先纪律：_out 先于写盘。
    _out(event="Stop")
    _round_state(project, "mark_silent", gate_status=_gate_probe(project)[0])


KNOWN_EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse",
                "PostToolUse", "Stop", "StopFailure")


EVENT_KEYS = ("hook_event_name", "event", "hookEventName", "eventName",
              "hook_type", "hookType", "type")


def _extract_event(data, raw=""):
    """兼容多种宿主字段名与嵌套 payload，取出已知事件名；取不到返回空串。

    设计理由：实测 WorkBuddy 桌面端触发了钩子，但传来的 JSON 不含
    hook_event_name/event，且可能含未转义 Windows 路径导致 json.loads 失败，
    全部落入 unknown 分支、认知上下文注入空转。
    这里按多候选键 + 嵌套 payload + 原始文本正则兜底机械提取，
    只做 MACHINE 级识别，不做语义判定。
    """
    if isinstance(data, dict):
        scopes = [data]
        for k in ("payload", "hook", "data", "input"):
            v = data.get(k)
            if isinstance(v, dict):
                scopes.append(v)
        for scope in scopes:
            for key in EVENT_KEYS:
                v = scope.get(key)
                if isinstance(v, str) and v in KNOWN_EVENTS:
                    return v
    # 兜底：原始文本正则提取（应对 json.loads 失败但字段名仍可见的情况）
    if raw:
        pat = r'"(?:%s)"\s*:\s*"([A-Za-z]+)"' % "|".join(EVENT_KEYS)
        m = re.search(pat, raw)
        if m and m.group(1) in KNOWN_EVENTS:
            return m.group(1)
    return ""


def main():
    # R33：看门狗必须早于 stdin.read()——宿主管道未关闭/无输入时 read 会无限阻塞，
    # 这是「江西水路」类慢盘/异常宿主场景下 30s 超时的首个嫌疑点。
    _arm_watchdog()
    event = ""
    raw = ""
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        data = {}
    event = _extract_event(data, raw)
    project = _project(data)
    try:
        if event in ("SessionStart", "SessionEnd"):
            if event == "SessionStart":
                _session_start(project, data)
            else:
                _append_trace(project, "SessionEnd", "")
                _out(event="SessionEnd")
        elif event == "UserPromptSubmit":
            _user_prompt(project, data)
        elif event == "PostToolUse":
            _post_tool(project, data)
        elif event in ("Stop", "StopFailure"):
            _stop(project, data)
        elif event == "PreToolUse":
            _append_trace(project, "PreToolUse", str(data.get("tool_name", ""))[:60])
            _out(event="PreToolUse")
        else:
            # 未识别时记录原始键名与前 100 字符，便于下一轮定位宿主字段结构（fail-open，不阻断）
            keys = ",".join(list(data.keys())[:10]) if isinstance(data, dict) else "non-dict"
            sample = raw[:100].replace("\n", " ").replace("\r", " ")
            _append_trace(project, event or "unknown", "keys=" + keys + " | raw=" + sample)
            _out(event=event)
    except Exception as e:
        _append_trace(project, "HOOK_ERROR", event + ":" + str(e)[:120])
        _out(event=event)


if __name__ == "__main__":
    main()
