#!/usr/bin/env python3
"""host_capability.py - 宿主能力边界声明的自洽探针（R197）。

判据量：声明-证据的**结构一致性**，不是"宿主是否真的生效"（那是运行时，属 MANUAL）。
    claim=auto     → 必须 hook=wired 且 hook_files 非空且 hook_events 非空
    claim=passive  → 必须 hook=absent 且 trigger 明确写"主动/才装载"
    claim=adapter  → 必须 verify_cmd 指向派生器，且 evidence 说明 frontmatter 不同
三态任一错配 → 报红（声明与证据自相矛盾＝假声明）。
另：unverified 字段存在时如实回显，不计入通过——诚实的未实测不是缺陷，但藏着不说就是。

用法：
  python scripts/host_capability.py              # 打印体检
  python scripts/host_capability.py --json       # JSON 输出
  python scripts/host_capability.py --selftest   # 自带负例：错配必须被抓
"""
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# R197/SS：config 源是引擎资产，不在目标项目里。不得用 root 拼——门禁 mode=target
# 下 root 指向被审计项目，发布到陌生项目必崩（SS 作用域错配）。与 verdict/essence
# 同纪律：引擎资产只能由 paths.eng() 解析。


def _source_path():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import paths as _paths
    return str(_paths.eng("archive", ".host-capability.json"))


CLAIM_RULES = {
    "auto": "hook=wired + hook_files 非空 + hook_events 非空",
    "passive": "hook=absent + trigger 明示主动装载",
    "adapter": "verify_cmd 指向派生器 + evidence 说明 frontmatter 派生",
}


def load(path=None):
    with open(path or _source_path(), encoding="utf-8") as f:
        return json.load(f)


def audit(data=None):
    d = data if data is not None else load()
    errors, warns, rows = [], [], []
    hosts = d.get("hosts") or {}
    if not hosts:
        errors.append("HC：宿主声明为空（无声明＝能力边界仍是黑洞）")
        return {"errors": errors, "warns": warns, "rows": rows, "n": 0}
    for name, h in hosts.items():
        claim = h.get("claim")
        hook = h.get("hook")
        hf = h.get("hook_files") or []
        he = h.get("hook_events") or []
        trig = h.get("trigger") or ""
        ev = h.get("evidence") or ""
        vc = h.get("verify_cmd") or ""
        bad = []
        if claim == "auto":
            if hook != "wired":
                bad.append("claim=auto 但 hook=%r" % hook)
            if not hf:
                bad.append("claim=auto 但 hook_files 空")
            if not he:
                bad.append("claim=auto 但 hook_events 空")
        elif claim == "passive":
            if hook != "absent":
                bad.append("claim=passive 但 hook=%r" % hook)
            if "主动" not in trig and "才装载" not in trig and "skill()" not in trig:
                bad.append("claim=passive 但 trigger 未明示主动装载")
        elif claim == "adapter":
            if "adapter" not in vc and "verify" not in vc:
                bad.append("claim=adapter 但 verify_cmd 未指向派生校验")
            if "frontmatter" not in ev:
                bad.append("claim=adapter 但 evidence 未说明 frontmatter 派生")
        else:
            bad.append("claim=%r 非三态之一（auto/passive/adapter）" % claim)
        if not ev:
            bad.append("evidence 缺失（声明无出处）")
        if not vc:
            warns.append("HC %s：无 verify_cmd（声明不可复算）" % name)
        if bad:
            errors.append("HC %s 声明错配：%s" % (name, "；".join(bad)))
        rows.append({
            "host": name,
            "claim": claim or "?",
            "hook": hook or "?",
            "status": "错配" if bad else "自洽",
            "unverified": h.get("unverified") or "",
        })
        if h.get("unverified"):
            warns.append("HC %s 未实测（如实挂账，不冒充已验）：%s"
                         % (name, h["unverified"]))
    return {"errors": errors, "warns": warns, "rows": rows, "n": len(hosts)}


def selftest():
    """负例必须被抓：错配、缺证据、非法三态、auto 无 hook。"""
    base = load()
    ok = True

    def expect(bad_data, label):
        nonlocal ok
        r = audit(bad_data)
        hit = bool(r["errors"])
        print("  %s：%s" % (label, "抓得住" if hit else "漏检（FAIL）"))
        ok = ok and hit

    bad = json.loads(json.dumps(base))
    bad["hosts"]["opencode"]["claim"] = "auto"
    expect(bad, "负例1 opencode 谎称 auto（实际 hook=absent）")

    bad = json.loads(json.dumps(base))
    bad["hosts"]["workbuddy"]["hook_files"] = []
    expect(bad, "负例2 workbuddy auto 但无 hook_files")

    bad = json.loads(json.dumps(base))
    bad["hosts"]["deepseek-harness"]["claim"] = "maybe"
    expect(bad, "负例3 非法 claim=maybe")

    bad = json.loads(json.dumps(base))
    bad["hosts"]["opencode"]["evidence"] = ""
    expect(bad, "负例4 声明无证据")

    r = audit(base)
    good = not r["errors"]
    print("  正例 现行声明自洽：%s" % ("通过" if good else "FAIL"))
    ok = ok and good
    print("selftest：%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    r = audit()
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("宿主能力边界体检（claim=auto/passive/adapter；只判声明自洽，运行时属 MANUAL）")
        for row in r["rows"]:
            tail = "  [未实测] %s" % row["unverified"] if row["unverified"] else ""
            print("  %-18s claim=%-8s hook=%-7s %s%s"
                  % (row["host"], row["claim"], row["hook"], row["status"], tail))
        for w in r["warns"]:
            print("  WARN %s" % w)
        for e in r["errors"]:
            print("  ERR  %s" % e)
        print("体检：%s（%d 宿主）" % ("FAIL" if r["errors"] else "PASS", r["n"]))
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
