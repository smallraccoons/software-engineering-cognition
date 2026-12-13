#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""peer_gate - 跨宿主对账「提升进默认 gate」的可选设计（U1，非实例实现）。

【定位：这是可选设计，不是默认门禁】
  - 本模块不修改 cognition_gate.py 的默认行为，也不被任何默认流程调用；
  - 是否把跨宿主对账提升进默认 gate 是**用户裁定项**：一旦提升，隔离副本 /
    未同步机会在 gate 当场判红，影响面由人裁定，不由实现者代决；
  - 第一性依据＝「开关参数化 + 双向自证，裁定权留人」：机制一次做齐
    （strict 开关真实改变 errors/warns/ok），正反例同场自证；人未来只需翻
    一个开关（strict=False→True，或把本模块接进 gate 的调用点），不必改判定逻辑。

【量纲纪律】沿用 host_sync R223 的分治：宿主张量是「真机安装点 + 声明」，
不是源侧闭包完整性。声明优先取 <root>/archive/.host-map.json，其次取调用方
注入的 hosts_map；两者皆无＝适用域外，只报 observation，零宿主绝不判绿。
有声明时复用 host_sync.host_audit 的公开接口：按 .host-capability.json 的
claim 分治（passive 走闭包逐文件哈希、adapter 走 dsh_skill_adapter
--verify-only、auto 为真相源 self），不另造第二套对账逻辑。

【自证】--selftest 全在 tempfile 内构造，不写正式 archive：
  S1 无声明 → observation / ok=True / errors=0 / note 不含「通过」字样；
  S2 注入 absent 宿主 + strict=False → ok=True、warns 非空、errors=0；
  S3 同一注入 + strict=True → ok=False、errors 非空；
  S4 临时构造同步态 + strict=True → ok=True（真 in-sync，不伪造）。

用法：
  python scripts/peer_gate.py --selftest
  python scripts/peer_gate.py --root <plugin-root> [--hosts '<json>'] [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import host_sync  # noqa: E402  复用公开接口 host_sync.host_audit

BAD_STATUSES = ("drifted", "stale", "absent")
KNOWN_STATUSES = ("in-sync", "self", "drifted", "stale", "absent")


def _engine_root():
    """默认 root：由 paths 解析引擎真相源，不写死字面路径。"""
    try:
        import paths
        return str(paths.ENGINE_ROOT)
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resolve_hosts(root, hosts_map):
    """返回 (hosts|None, where, err)。声明源优先级：archive 文件 > 注入 map。"""
    path = os.path.join(root, "archive", ".host-map.json")
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            return None, "archive/.host-map.json", "PEER 宿主安装点声明不可解析：%s" % exc
        if isinstance(data, dict) and isinstance(data.get("hosts"), dict):
            data = data["hosts"]
        if not isinstance(data, dict):
            return {}, "archive/.host-map.json", "PEER 宿主安装点声明格式非法（须 name->path 或含 hosts 字段）"
        out = {}
        for name, val in data.items():
            if isinstance(val, str):
                out[str(name)] = val
            elif isinstance(val, dict) and isinstance(val.get("path"), str):
                out[str(name)] = val["path"]
        return out, "archive/.host-map.json", None
    if isinstance(hosts_map, dict) and hosts_map:
        out = {str(k): str(v) for k, v in hosts_map.items() if isinstance(v, str)}
        if out:
            return out, "hosts_map", None
    return None, "", None


def _counts(rows):
    c = {s: 0 for s in KNOWN_STATUSES}
    for r in rows:
        s = str(r.get("status", "?"))
        c[s] = c.get(s, 0) + 1
    return c


def _count_line(c):
    return ", ".join("%s=%d" % (s, c.get(s, 0)) for s in KNOWN_STATUSES)


def verify_peers(root, hosts_map=None, strict=False):
    """跨宿主对账的可选门面。返回 dict 至少含 ok/mode/rows/errors/warns/note。

    strict=False（默认）把 drifted/stale/absent 降为 WARN，ok=True，但 note
    如实报数，不得表述为同步正常；strict=True 把它们升为 ERR，ok=False。
    零宿主声明只返回 observation，不以空集冒充 PASS。
    """
    root = root or _engine_root()
    hosts, where, err = _resolve_hosts(root, hosts_map)
    if err:
        return {
            "ok": False, "mode": "declared", "rows": [], "errors": [err],
            "warns": [], "note": "声明自身不可复算，fail-closed；未执行宿主对账",
            "strict": bool(strict), "hosts": 0, "counts": _counts([]),
            "source": where, "n_bad": 0,
        }
    if not hosts:
        head = "宿主安装点声明为空；" if where else "未声明宿主安装点，隔离副本不适用；"
        return {
            "ok": True, "mode": "observation", "rows": [], "errors": [],
            "warns": [],
            "note": head + "非 PASS、非 FAIL，零宿主不判绿，仅观察态",
            "strict": bool(strict), "hosts": 0, "counts": _counts([]),
            "source": where, "n_bad": 0,
        }

    audit = host_sync.host_audit(hosts, source=root)
    rows = [dict(r) for r in (audit.get("rows") or [])]
    raw_errors = list(audit.get("errors") or [])
    raw_warns = list(audit.get("warns") or [])
    c = _counts(rows)
    bad = [r for r in rows if str(r.get("status")) in BAD_STATUSES]
    n_bad = len(bad)

    if strict:
        errors, warns, ok = raw_errors, raw_warns, not raw_errors
        note = ("宿主对账（strict，可选提升开关已开）：声明 %d 宿主；%s；"
                "不一致 %d 条已入 ERR（%s）"
                % (len(hosts), _count_line(c), n_bad, "FAIL" if not ok else "无 ERR"))
        bucket = "ERR"
    else:
        errors = []
        warns = list(raw_warns)
        for r in bad:
            warns.append("PEER %s：%s（advisory 未提升进 gate，降为 WARN）"
                         % (r.get("host", "?"), r.get("status")))
        for e in raw_errors:
            warns.append("PEER 底层裁定如实转 WARN：%s" % e)
        ok = True
        note = ("宿主对账（advisory，默认不进 gate）：声明 %d 宿主（来源 %s）；%s；"
                "不一致 %d 条按 WARN 如实挂账，未判绿（非 PASS）"
                % (len(hosts), where, _count_line(c), n_bad))
        bucket = "WARN"

    for r in rows:
        r["_peer_bucket"] = bucket if str(r.get("status")) in BAD_STATUSES else "INFO"
    return {
        "ok": ok, "mode": "strict" if strict else "advisory", "rows": rows,
        "errors": errors, "warns": warns, "note": note,
        "strict": bool(strict), "hosts": len(hosts), "counts": c,
        "source": where, "n_bad": n_bad,
    }


def _selftest():
    """四例全部走 tempfile；任一断言失败即 FAIL，不放宽断言。"""
    ok_all = True

    def case(label, cond, detail=""):
        nonlocal ok_all
        ok_all = ok_all and bool(cond)
        print("  %s：%s%s" % (label, "PASS" if cond else "FAIL",
                              ("（%s）" % detail) if detail else ""))

    tmp_root = tempfile.mkdtemp(prefix="peer_gate_selftest_")
    try:
        # S1 无声明：适用域外，不因零宿主判绿；note 不含「通过」字样。
        r1 = verify_peers(tmp_root)
        case("S1 无声明 observation", r1["mode"] == "observation" and r1["ok"]
             and not r1["errors"] and "通过" not in r1["note"],
             "mode=%s errors=%d" % (r1["mode"], len(r1["errors"])))

        # S2/S3 同一 absent 注入，strict 两态对照；并验证 archive 声明优先于 hosts_map。
        host_root = os.path.join(tmp_root, "case23")
        os.makedirs(os.path.join(host_root, "archive"))
        ghost = os.path.join(tmp_root, "no-such-host-install")
        with open(os.path.join(host_root, "archive", ".host-map.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"ghost": ghost}, f)
        r2 = verify_peers(host_root, hosts_map={"ignored": ghost}, strict=False)
        case("S2 absent advisory 降 WARN", r2["ok"] and r2["warns"]
             and not r2["errors"] and len(r2["rows"]) == 1
             and r2["rows"][0]["host"] == "ghost",
             "warns=%d errors=%d 声明源=%s" % (len(r2["warns"]), len(r2["errors"]), r2["source"]))
        r3 = verify_peers(host_root, hosts_map={"ignored": ghost}, strict=True)
        case("S3 absent strict 升 ERR", not r3["ok"] and r3["errors"]
             and r3["rows"][0]["_peer_bucket"] == "ERR",
             "warns=%d errors=%d" % (len(r3["warns"]), len(r3["errors"])))

        # S4 真同步态：临时构造源与宿主闭包逐文件一致，capability 声明 passive 走哈希分支。
        sync_root = os.path.join(tmp_root, "case4")
        src = os.path.join(sync_root, "src")
        dst = os.path.join(sync_root, "host")
        for sub in ("references", "scripts", "archive"):
            os.makedirs(os.path.join(src, sub))
        cap = {"hosts": {"mirror": {
            "claim": "passive", "hook": "absent", "hook_events": [],
            "trigger": "模型主动装载", "evidence": "selftest 临时声明",
            "verify_cmd": "host_sync --verify-hosts"}}}
        payload = {
            "SKILL.md": "---\nname: peer-selftest\ndescription: temp closure\n---\n# t\n",
            "references/01-t.md": "# temp ref\n",
            "scripts/dummy.py": "# temp entry\n",
            "archive/.host-capability.json": json.dumps(cap, ensure_ascii=False),
            "archive/.host-map.json": json.dumps({"mirror": dst}, ensure_ascii=False),
        }
        for rel, text in payload.items():
            with open(os.path.join(src, *rel.split("/")), "w", encoding="utf-8") as f:
                f.write(text)
        shutil.copytree(src, dst)
        r4 = verify_peers(src, strict=True)
        case("S4 同步态 strict 真 in-sync", r4["ok"] and not r4["errors"]
             and r4["rows"] and r4["rows"][0]["status"] == "in-sync"
             and r4["counts"]["in-sync"] == 1,
             "status=%s errors=%d checked=%s"
             % (r4["rows"][0]["status"] if r4["rows"] else "?",
                len(r4["errors"]), r4["rows"][0].get("checked") if r4["rows"] else "?"))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    print("selftest：%s" % ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="跨宿主对账可选设计（默认不进 gate）")
    ap.add_argument("--root", default="", help="插件根目录；缺省由 paths 解析")
    ap.add_argument("--hosts", default="", help='宿主安装点 JSON map；archive/.host-map.json 优先')
    ap.add_argument("--strict", action="store_true", help="把不一致升为 ERR（裁定后才开启）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return _selftest()

    hosts_map = None
    if a.hosts.strip():
        try:
            hosts_map = json.loads(a.hosts)
        except json.JSONDecodeError as e:
            print("--hosts 不是合法 JSON：%s" % e)
            return 2
    r = verify_peers(a.root or _engine_root(), hosts_map=hosts_map, strict=a.strict)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("跨宿主对账（可选设计，默认不进 gate）：mode=%s" % r["mode"])
        for row in r["rows"]:
            print("  %s" % row)
        for w in r["warns"]:
            print("  WARN %s" % w)
        for e in r["errors"]:
            print("  ERR  %s" % e)
        print("  NOTE %s" % r["note"])
        label = ("OBSERVATION" if r["mode"] == "observation"
                 else ("FAIL" if not r["ok"] else ("WARN" if r["n_bad"] else "CLEAN")))
        print("结论：%s" % label)
    return 1 if (a.strict and r["errors"]) else 0


if __name__ == "__main__":
    sys.exit(main())
