#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进化信号归一化器（R51）：继承游戏 R76「冲突/重复/失误＝进化信号」。

判据量对齐：信号的缺陷量是「检出后未消费」，不是「检出条数」。
因此本脚本读三类**既有检测器**的真值，归一化后接 R41 四条件准入闸门，
通过者产出「候选增量 + 强制 JR 标记」；未通过者只记 signal 不升候选。

硬边界（用户裁定：纯机检标记，不入容量域）：
  1. 载体为冷域 JSON（project/.workbuddy/cognition-signals.json），
     不写 references/、不写三本治理台账、不取号、不计入 REF。
  2. 不新增第六类生长；复用 N/M/D/C/R 五类的既有判定。
  3. 不自动升 formal；evaluation→formal 仍须 R301+R2（MANUAL）。
  4. 判据量＝R29 真实决策差异（拦下/修正/拒绝/改写判据 + 证据指针），
     形式复述不计。

三类信号来源（读真值，不自造）：
  冲突 conflict : cognition_gate --json 的 warnings 中「同号/张力/越界/孤儿」类
                  + criteria_taxonomy.check 的 orphan/stale/cross_layer/self_ref/tension
  重复 repeat   : growth-ledger 最近轮的 S9 原地循环/R29 形式复述标记
                  + state.objects 的 count 已达门槛但 gate_consumer null
  失误 failure  : scripts/negatives/ 目录负样本存在且可执行（判红能力在场）
                  + gate errors 中的 fail-closed 类

用法：
  python evolution_signal.py --project <dir> [--json] [--apply]
  --apply 时才写冷域标记；默认只读并打印判定（供 gate 与负例调用）。
退出码：0 通过（含无信号）；1 检出信号但未消费（须人工 JR）；2 环境错误。
"""
import argparse
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GATE = HERE / "cognition_gate.py"
SIGNAL_FILE = "cognition-signals.json"

# R76 三类信号的机检键（继承原名，不新造第六类）
KINDS = ("conflict", "repeat", "failure")


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _env_error(msg, project):
    """环境错误分支须返回与正常分支**同构**的契约（R213）。

    旧实现只返 {environment_error, errors, warnings}，main 的 print 读
    result['signal_count']/['carrier']/['by_kind'] 直接 KeyError——判据自己
    的错误路径比正常路径少一截字段，等于"出错时反而不可观测"。契约形态
    必须与 evaluate() 的正常 result 一致，只是各计数为 0、admitted=False。
    """
    return {
        "environment_error": msg, "errors": [], "warnings": [],
        "at": _now(), "project": str(project), "kinds": list(KINDS),
        "signal_count": 0, "by_kind": {k: 0 for k in KINDS},
        "signals": [], "admitted": False, "reasons": [msg],
        "unconsumed": False, "carrier": str(
            Path(project) / ".workbuddy" / "cognition-signals.json"),
        "capacity_domain": "COLD_ONLY",
        "hard_guards": ["不入 references/", "不写三本台账", "不取号",
                        "AUTO→formal 需 R2"],
        "next_action": "环境错误：判据不可执行，不代判",
    }


def _run_gate(project, gate=GATE):
    """跑 gate --json，只取 errors/warnings 真值；不解释、不代判。

    R51 自证修正：gate 路径由参数注入，不再写死模块常量——
    旧版副本负例删 gate 后仍跑真实插件，环境错误判红失效（R49 同构缺陷）。
    R213：超时阈值 30→120——门禁实测 42s（含 PKA 隔离副本），30s 会
    environment_error 掉整条链且返回体缺字段；阈值须随被调方实测耗时演进。
    """
    if not Path(gate).exists():
        return _env_error("gate 不存在：" + str(gate), project)
    try:
        py = sys.executable
        out = subprocess.run(
            [py, str(gate), "--project", str(project), "--json"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )
        if out.returncode not in (0, 1, 2) or not out.stdout.strip().startswith("{"):
            return _env_error("gate 输出非法 JSON (exit=%d)" % out.returncode, project)
        data = json.loads(out.stdout)
        return data
    except Exception as e:
        return _env_error(str(e), project)


def _run_taxonomy():
    """读判据分类学真值；其 cross_layer 是硬护栏，其余是体检位。"""
    try:
        sys.path.insert(0, str(HERE))
        import criteria_taxonomy as ct
        f = ct.check(str(ROOT))
        sys.path.remove(str(HERE))
        return f
    except Exception as e:
        try:
            sys.path.remove(str(HERE))
        except ValueError:
            pass
        return {"environment_error": str(e)}


def detect_conflict(gate_data, tax):
    """冲突信号：语义张力 / 同号碰撞 / 判据越界 / 孤儿。"""
    sig = []
    for w in gate_data.get("warnings", []):
        if any(k in w for k in ("张力", "同号", "碰撞", "越界", "孤儿", "未取号")):
            sig.append({"kind": "conflict", "source": "gate.warn", "evidence": w[:160]})
    for key in ("orphan", "stale", "cross_layer", "tension", "invalid_cell"):
        for item in tax.get(key, []):
            sig.append({"kind": "conflict", "source": "taxonomy." + key,
                        "evidence": json.dumps(item, ensure_ascii=False)[:160]})
    return sig


def detect_repeat(ROOT_PATH, gate_data):
    """重复信号：S9 原地循环 / R29 形式复述 / 达门槛无消费守卫。"""
    sig = []
    try:
        state = json.loads((ROOT_PATH / "state.json").read_text(encoding="utf-8"))
        for obj in state.get("objects", []):
            cnt = str(obj.get("count", ""))
            m = re.match(r"(\d+)/(\d+)", cnt)
            if m and int(m.group(1)) >= 3 and obj.get("gate_consumer") is None:
                sig.append({"kind": "repeat", "source": "state.uncoupled",
                            "evidence": "%s %s 达门槛但无消费守卫" % (obj.get("id"), cnt)})
    except Exception as e:
        sig.append({"kind": "repeat", "source": "state.error", "evidence": str(e)[:120]})
    for w in gate_data.get("warnings", []):
        if any(k in w for k in ("原地循环", "复述", "重复")):
            sig.append({"kind": "repeat", "source": "gate.warn", "evidence": w[:160]})
    return sig


def detect_failure(gate_data):
    """失误信号：真实执行失败 / 判红能力缺失。

    R51 自证修正：旧版把「负样本在场」当失误信号，属恒真假阳性——
    每轮必报，正是噪声化风险本身。缺陷量是「判红能力缺席」，不是「在场」。
    """
    sig = []
    for e in gate_data.get("errors", []):
        if any(k in e for k in ("失败", "超时", "非法", "空", "缺", "越出")):
            sig.append({"kind": "failure", "source": "gate.error", "evidence": e[:160]})
    neg = HERE / "negatives"
    n = len(list(neg.glob("*.py"))) if neg.is_dir() else 0
    if n == 0:
        sig.append({"kind": "failure", "source": "negatives.absent",
                    "evidence": "无负样本目录，判红能力缺席"})
    return sig


def load_state(project):
    p = Path(project) / ".workbuddy" / SIGNAL_FILE
    if p.exists():
        try:
            return p, json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return p, {}
    return p, {}


def admission(sig, state, gate_data):
    """R41 四条件准入：只判机械前置，不代判 R301 真伪/R2 签收。
    返回 (accepted, reasons)。真实决策差异须由调用方在 ledger 中带指针登记。"""
    reasons = []
    if not sig:
        return False, ["无信号"]
    # 条件 1/2：gate 必须可执行且当前非环境错误（机制在位）
    if gate_data.get("environment_error"):
        return False, ["gate 环境错误，机制不可执行"]
    # 条件 3：信号须带 evidence 指针（决策差异可定位）
    if not all(x.get("evidence") for x in sig):
        return False, ["信号缺 evidence 指针"]
    # 条件 4：形式复述不计——同 source+evidence 已在 carrier 中则不重复计数
    seen = set()
    for rec in state.get("signals", []):
        seen.add((rec.get("source"), rec.get("evidence")))
    fresh = [x for x in sig if (x.get("source"), x.get("evidence")) not in seen]
    if not fresh:
        return False, ["全部为形式复述（R29 不计）"]
    return True, ["新增 %d 条带指针信号" % len(fresh)]


def check_no_auto_formal(root=ROOT):
    """硬护栏独立复证：任何 AUTO→formal 迁移判红（R41 hard_guard_no_auto_formal）。

    不依赖 criteria_taxonomy 的解析成功——信号入口是独立防线。
    """
    bad = []
    try:
        state = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        for t in state.get("transitions", []):
            if str(t.get("judge", "")).upper() == "AUTO" and "formal" in str(t.get("to", "")):
                bad.append({"from": t.get("from"), "to": t.get("to")})
    except Exception as e:
        bad.append({"parse_error": str(e)[:120]})
    return bad


def evaluate(project, apply=False, skill_root=ROOT):
    guard = check_no_auto_formal(skill_root)
    if guard:
        return 2, {"hard_guard_violation": guard,
                   "note": "AUTO→formal 穿透，信号入口拒绝服务（R41）"}, []

    gate_data = _run_gate(project, Path(skill_root) / "scripts" / "cognition_gate.py")
    if gate_data.get("environment_error"):
        return 2, {"environment_error": gate_data["environment_error"]}, []

    tax = _run_taxonomy()
    signals = (detect_conflict(gate_data, tax) +
               detect_repeat(ROOT, gate_data) +
               detect_failure(gate_data))
    p, st = load_state(project)
    ok, reasons = admission(signals, st, gate_data)

    result = {
        "at": _now(),
        "project": str(project),
        "kinds": list(KINDS),
        "signal_count": len(signals),
        "by_kind": {k: sum(1 for s in signals if s["kind"] == k) for k in KINDS},
        "signals": signals,
        "admitted": ok,
        "reasons": reasons,
        "unconsumed": bool(ok and not apply),
        "carrier": str(p),
        "capacity_domain": "COLD_ONLY",
        "hard_guards": [
            "不入 references/", "不写三本台账", "不取号",
            "不自动升 formal", "不新增第六类生长",
        ],
        "next_action": "强制 JR 三问（人工）" if ok else "保持机检标记，不升候选",
    }

    if apply and ok:
        st.setdefault("signals", [])
        seen = {(r.get("source"), r.get("evidence")) for r in st["signals"]}
        for s in signals:
            key = (s.get("source"), s.get("evidence"))
            if key not in seen:
                rec = dict(s)
                rec["at"] = result["at"]
                st["signals"].append(rec)
                seen.add(key)
        st["last_eval"] = result["at"]
        st["admitted_total"] = int(st.get("admitted_total", 0)) + 1
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

    # 退出码：gate 环境错误 2；有未消费的新信号 1；无信号/已消费/仅形式复述 0
    # 旧版用 signals 非空判 1 → apply 后仍恒报 1（假阳性）；判据量对齐「未消费」。
    exit_code = 2 if result.get("environment_error") else (1 if result["unconsumed"] else 0)
    return exit_code, result, signals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--skill-root", default=str(ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    code, result, _ = evaluate(Path(a.project).resolve(), apply=a.apply,
                               skill_root=Path(a.skill_root).resolve())
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("进化信号（R76）：%d 条；准入=%s" % (result["signal_count"], result.get("admitted")))
        for k in KINDS:
            print("  %-9s %d" % (k, result["by_kind"][k]))
        for r in result.get("reasons", []):
            print("  - " + r)
        print("载体：%s（%s）" % (result["carrier"], result["capacity_domain"]))
        print("下一步：%s" % result["next_action"])
    return code


if __name__ == "__main__":
    sys.exit(main())
