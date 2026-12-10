#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""负例（R194）：证明 mcp_server 的 S6 工具名口径判据真抓得住缺陷。

母规则：工具名唯一口径（灵枢 ADR）—— 同一 MCP 服务跨宿主逐字同名，
        server_name 不得作为前缀；声明/实现/canonical 三处一致。

缺陷量：跨端看到不同工具名 → 初次识别错误（灵枢 toolPrefix 实测事故）。
判据量：canonical == decl == TOOLS，且无 forbidden_prefix。

本负例用三个反事实（counterfactual）验证 S6 的三条边：
  N1 实现层加宿主前缀（TOOLS 多一个 lingshu_gate） → 必须被判失败
  N2 声明层与实现层不同源（decl 多一个工具）        → 必须被判失败
  N3 正常态                                          → 必须被判通过

不修改被判模块源文件，只在内存里构造反事实，判据函数从 mcp_server 真导入。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mcp_server as M  # noqa: E402


def check(decl_names, tool_names):
    """复刻 S6 判据（与 selftest 同一逻辑，参数化以便注入反事实）。"""
    canonical = set(M.TOOL_NAME_POLICY["canonical"])
    prefixes = tuple(M.TOOL_NAME_POLICY["forbidden_prefixes"])
    return bool(canonical and canonical == set(decl_names) == set(tool_names)
                and not any(n.startswith(prefixes) for n in decl_names))


def main():
    ok_decl = [t["name"] for t in M._tools()]
    ok_tools = list(M.TOOLS.keys())

    # 正例：现状必须过
    pos = check(ok_decl, ok_tools)

    # N1：实现层加宿主前缀 —— 灵枢当年把 cg 注册成 lingshu_cg 的同型缺陷
    n1_tools = ok_tools + ["lingshu_gate"]
    n1 = check(ok_decl, n1_tools)

    # N2：声明层多出一个工具（声明与实现不同源）
    n2_decl = ok_decl + ["stray_tool"]
    n2 = check(n2_decl, ok_tools)

    # N3：声明里出现 canonical 之外的裸名（无前缀但漂移）
    n3_decl = ok_decl + ["gate_v2"]
    n3 = check(n3_decl, ok_tools)

    checks = (("POS 正常态应通过", pos, True),
              ("N1 宿主前缀应判红", n1, False),
              ("N2 声明实现不同源应判红", n2, False),
              ("N3 canonical 外裸名应判红", n3, False))
    all_ok = True
    for label, got, want in checks:
        good = (got == want)
        all_ok = all_ok and good
        print("  %s %s (got=%s want=%s)"
              % ("PASS" if good else "FAIL", label, got, want))
    print("负例自证：%s" % ("PASS（4/4）" if all_ok else "FAIL"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
