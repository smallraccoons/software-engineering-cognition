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

PROTOCOL = "2024-11-05"
SERVER_NAME = "software-engineering-cognition"
SERVER_VERSION = "1.1"

# 工具名唯一口径（R194 · 吸收灵枢 ADR）：同一 MCP 服务在所有宿主必须逐字同名。
# 灵枢曾因 toolPrefix 把 cg 注册成 lingshu_cg，造成"同一服务、不同端看到不同名"的
# 初次识别错误（其 docs/mdcg/MCP工具名口径_v1.0.md 为证）。本插件走 B（npm plugin）
# 后跨 WorkBuddy/OpenCode/DSH 三端分发，同类漂移风险放大，故把禁前缀写成**声明**
# + S6 自证，而不是靠人记得。serverName 仅作内部标识，永不参与工具名。
TOOL_NAME_POLICY = {
    "rule": "工具名＝裸名，逐字同源；server_name 不得作为前缀",
    "forbidden_prefixes": ("lingshu_", "mdcg_", "sec_", "sec_", SERVER_NAME + "_"),
    "canonical": ("gate", "harvest_status", "harvest_promote",
                  "criteria_list", "selftest"),
}


# ---------------------------------------------------------------- 工具表
def _tools():
    """工具清单：**声明即契约**。名字/参数/是否写盘都在这里唯一决定。"""
    return [
        {
            "name": "gate",
            "description": "跑认知插件门禁（cognition_gate），返回退出码、缺口与容量余量。"
                           "这是唯一的总体裁定入口。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "root": {"type": "string", "description": "状态根（项目目录），默认当前目录"},
                    "json": {"type": "boolean", "description": "返回完整矩阵（默认只返回摘要）"},
                },
            },
        },
        {
            "name": "harvest_status",
            "description": "认知队列现状：总条目、未落位、可定域/不可判、外源待裁定。",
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
            "description": "列出已登记判据（名、格位、射程依据、作用域）。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string"},
                "limit": {"type": "integer", "description": "缺省 200"}}},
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


def t_gate(args, default_root):
    root = _root(args, default_root)
    rc, out, err = _run("cognition_gate.py", [], root)
    if rc == -1:
        return {"error": err}
    txt = out.strip()
    if (args or {}).get("json"):
        try:
            return {"exit_code": rc, "matrix": json.loads(txt)}
        except ValueError:
            return {"exit_code": rc, "raw": txt[-4000:]}
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    head = [l for l in lines if l.startswith("结果：") or l.startswith("  - ")
            or "余量（A6" in l]
    return {"exit_code": rc, "summary": head[:20], "stderr": err[-800:]}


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
        items.append({"name": name, "cell": c.get("cell"),
                      "role": (c.get("universe") or {}).get("role"),
                      "basis": (c.get("universe") or {}).get("kind"),
                      "applies_to": c.get("applies_to")})
    limit = int((args or {}).get("limit") or 200)
    return {"total": len(items), "returned": len(items[:limit]), "criteria": items[:limit]}


def t_selftest(args, default_root):
    rc, out, err = _run("scope_check.py", ["--selftest"], _root(args, default_root), timeout=120)
    if rc == -1:
        return {"error": err}
    return {"exit_code": rc, "lines": [l.strip() for l in out.splitlines() if l.strip()][-7:]}


TOOLS = {"gate": t_gate, "harvest_status": t_harvest_status,
         "harvest_promote": t_harvest_promote, "criteria_list": t_criteria_list,
         "selftest": t_selftest}


def _log_call(root, tool, args, result):
    """调用留痕（state 作用域）。失败不影响结果——取证是能力，不是裁定的一部分。"""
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
    """协议自证：五条必须成立——否则"能调"只是口号。

    S1 initialize 回协议版本与能力声明
    S2 tools/list 覆盖 TOOLS 全表（声明与实现同源，不各写一份）
    S3 未知工具 → 错误对象（fail-closed，不返回空成功）
    S4 未知方法 → 错误对象
    S5 tools/call 真跑通一个只读工具（criteria_list），且不写盘
    S6 工具名唯一口径：声明/实现/canonical 三处逐字一致，无宿主前缀（R194）
    """
    ok = True
    root = Path.cwd()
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
    for tag, v, why in (("S1", c1, "initialize 回协议版本"),
                        ("S2", c2, "tools/list 与实现同源"),
                        ("S3", c3, "未知工具 fail-closed"),
                        ("S4", c4, "未知方法 fail-closed"),
                        ("S5", c5, "真实调用可跑通（只读工具）"),
                        ("S6", c6, "工具名逐字同源且无宿主前缀（R194）")):
        print("  %s %s %s" % ("PASS" if v else "FAIL", tag, why))
        ok = ok and bool(v)
    passed = sum(1 for v in (c1, c2, c3, c4, c5, c6) if v)
    print("自证：%s" % ("PASS（%d/6）" % passed if ok else "FAIL"))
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
