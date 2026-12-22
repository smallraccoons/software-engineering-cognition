#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R290 级联自动重扫（rescan）—— 治「改一处→多派生陈旧→人记顺序手扫」的循环。

第一性（R290）：用户问的循环根因不是「判据变了要重扫」（那是设计），而是
**「级联失效 → 手工按顺序重扫」**：改 criteria-index 一处 → 14 个派生件 src_hash 失效
→ 我要凭记忆按依赖顺序逐个 `--write`（顺序错了 self_health 又 stale）→ specimens 又变。

第一性方案：**失效判据已在门禁里可复算（「XX 清单陈旧：src_hash a ≠ 现行 b」），
那就「谁 stale 就重扫谁」迭代到收敛**——依赖拓扑隐含在收敛迭代里，不由人记顺序。
（图不显式建：A 依赖 B 时，只有 B 扫完 A 才不 stale，迭代自然按序。）

机制：
  rescan.py --auto [--max-rounds N]
    loop ≤ N 次:
      跑 gate --json → 抓「陈旧」类错误 → 映射到出口（脚本+args）
      → 跑出口 → 再判；无陈旧则停
    映射权威源 = active_cognition_loop.ACTION_SPECS（trigger 短语 → 动作真出口）。

元认知（M-194）：**「级联失效的修复不必人记顺序——失效判据可复算就能迭代收敛」**。

## R409 根因修复（非实例修复）：为什么此前 --auto 4 轮不收敛（stale 8→10→11→10）

实测 10 条陈旧错误：7 条未映射 + 3 条误映射，唯一映射对的 negderived 还被喂了
它不认识的 --write（静默落进 audit 分支，什么都没写）。四个机制缺陷：

  D1 args 硬编码：rescan_once 对所有脚本硬编码 --write。negderived.py 的 CLI 只认
     --scan（main: `if "--scan" in argv`），--write 落进 audit 分支不落盘、rc=1 被静默
     吞掉——「红形态清单陈旧」永无出口。修法：出口 args 取自 ACTION_SPECS 权威表
     （每动作自带 script+args），rescan 不再猜 args。
  D2 引用当报告：_script_index 用 setdefault + 字母序扫描，active_cognition_loop.py 的
     ACTION_SPECS trigger 表**引用**了他脚本的陈旧短语（「多域元认知清单陈旧」「自身
     健康视图陈旧」），字母序早于 meta_domain.py/self_health.py → 映射被抢。跑 ACL
     --write 对那两条是无效功，反而重写 ACL 计划污染下游（stale 计数漂移 8→10→11 的
     直接原因）。修法：主索引直接由 ACTION_SPECS trigger 表构建（每短语恰属一个动作，
     args 权威）；兜底扫描层多脚本命中时优选「报告方」（errors.append/errs.append 含
     该短语的脚本），引用方不再抢占。
  D3 格式串永配：ACL 报 EXEC 收据类错误的短语是格式串「%s 执行层缺有效收据或输出已
     陈旧」，索引短语含字面 %s，与真实错误文本永不相配 → EXEC 类永无映射；且其出口
     本就不是 --write（只重派计划不产生收据），而是 --execute <action>（真跑动作脚本+
     写收据）。修法：专项规则提取动作名 → 批量进一次 ACL --execute 调用，执行器内部
     按 after 拓扑排序（复用既有机制，不重造轮子）。
  D4 包装前缀遮蔽：「PORT P1 隔离副本门禁未通过：」18 字前缀把短语推出
     e[:len(phrase)+8] 匹配窗 → 4 条 PORT 转述全未映射。修法：匹配前先剥 PORT/PKA
     包装前缀（与 recurrence_sop._known_for 同型）。

另：未映射项每轮显式上报（遥测轮次映射等「人工登记类」不属 rescan 职责，不伪造
收敛）；连续两轮陈旧集合相同 = 停滞，提前停止并报告（疑似机制自指死锁，须人工）。
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# R291 自动推导（取代 R290 的手写关键词表）：按「陈旧」短语建索引。
# R409：SPECIAL 值改为 (脚本, args) 二元组——args 必须是动作真出口
# （negderived 的出口是 --scan 而非 --write，R409-D1 根因）；此项与 ACTION_SPECS
# 冗余，保留它只为 ACL 导入失败时仍有正确兜底。
SPECIAL = {"红形态清单陈旧": ("negderived.py", ["--scan"])}
_PHRASE_RE = re.compile(r"([\"'])((?:(?!\1).)*陈旧(?:(?!\1).)*)\1")
# R409-D4：包装前缀（PORT 隔离副本转述 / PKA 初始化后缺口）——匹配前剥离，
# 与 recurrence_sop._known_for 的前缀剥离同型；否则前缀把短语推出匹配窗，永无映射。
_WRAPPER_RE = re.compile(
    r"^(?:PORT\s+P\d+\s+隔离副本门禁未通过|PKA\s+K\d+\s+初始化后仍有缺口)[:：]\s*")
# R409-D3：EXEC 收据类错误由 ACL 的格式串报出（"%s 执行层缺有效收据或输出已陈旧"），
# 短语索引永不相配；专项规则提取动作名 → ACL --execute <action>（真跑+写收据）。
_EXEC_ERR_RE = re.compile(r"EXEC-(\w+)\s+执行层缺有效收据或输出已陈旧")


def _action_specs():
    """ACTION_SPECS 权威表（动作 → script/args/outputs/trigger，单一真相源）。
    导入失败降级为空 dict——映射全部落兜底扫描层，不抛异常（fail-soft）。"""
    try:
        import active_cognition_loop as _acl
        return dict(_acl.ACTION_SPECS)
    except Exception:
        return {}


def _trigger_index():
    """R409-D2 主索引：trigger 短语 → (脚本, args)。
    由 ACTION_SPECS 构建：每短语恰属一个动作，无 setdefault 抢占问题；args 是
    动作真出口（negderived=--scan、topology=--build…），不再硬编码 --write。"""
    out = {}
    for _act, spec in _action_specs().items():
        spec = spec or {}
        trig = str(spec.get("trigger") or "")
        phrase = trig.split("：")[0].strip()
        if len(phrase) < 4:
            continue
        script = str(spec.get("script") or "")
        if not script:
            continue
        name = Path(script).name
        if name == "rescan.py" or ".bak" in name:
            continue
        args = list(spec.get("args") or ["--write"])
        out.setdefault(phrase, (name, args))
    out.update(SPECIAL)
    return out


def _emit_pref(text, phrase):
    """R409-D2：该脚本是否「报告」此短语（errors.append/errs.append 内含该短语）。
    引用方（ACL trigger 表、journey_review SLEEP_KEYWORDS 等）不算报告方。"""
    return re.search(r"(?:errors|errs)\.append\([^\n]{0,80}?"
                     + re.escape(phrase), text) is not None


def _scan_index(root=None):
    """兜底层 {短语: (脚本, ["--write"])}：补 ACTION_SPECS 未覆盖的短语。
    R409-D2：多脚本含同一短语时优选报告方（errors.append 含该短语者）；
    全部非报告方时保持字母序首个（原行为）。非 ACTION 短语无权威 args，仍 --write。"""
    root = root or ROOT
    texts = {}
    for p in sorted((Path(root) / "scripts").glob("*.py")):
        if p.name == "rescan.py" or ".bak" in p.name:
            continue
        try:
            texts[p.name] = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
    cands = {}
    for name, t in texts.items():
        for m in _PHRASE_RE.finditer(t):
            phrase = m.group(2).split("：")[0].strip()
            if len(phrase) >= 4 and "陈旧" in phrase:
                cands.setdefault(phrase, []).append((name, t))
    out = {}
    for phrase, hits in cands.items():
        emitter = next(((n, t) for n, t in hits if _emit_pref(t, phrase)), hits[0])
        out[phrase] = (emitter[0], ["--write"])
    return out


def _script_index(root=None):
    """{短语: (脚本, args)}：主索引（ACTION_SPECS trigger）覆盖兜底扫描层。"""
    idx = _scan_index(root)
    idx.update(_trigger_index())
    return idx


def _exec_remedy_script(root=None):
    """报「EXEC-* 执行层缺有效收据或输出已陈旧」的脚本 = 收据执行器
    （其 validate() 报该文本、其 execute() 写收据）。推导而非硬编码，防改名腐烂。"""
    root = root or ROOT
    for p in sorted((Path(root) / "scripts").glob("*.py")):
        if p.name == "rescan.py" or ".bak" in p.name:
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "执行层缺有效收据或输出已陈旧" in t and "errors.append" in t:
            return p.name
    return "active_cognition_loop.py"  # fail-closed 缺省：收据执行器的现名


def _match_remedy(core, idx):
    """core = 已剥包装前缀的错误文本。返回 (脚本, args) 或 None。
    R409-D2：多短语命中时取匹配位置最小、短语最长者（最specific优先）——
    「清单陈旧」这类泛化短语不得抢占「多域元认知清单陈旧」这类具体短语。"""
    best = None
    for phrase, remedy in idx.items():
        pos = core.find(phrase)
        if pos < 0 or pos > 8:   # 剥前缀后仍允许 ≤8 字残前缀
            continue
        key = (pos, -len(phrase))
        if best is None or key < best[0]:
            best = (key, remedy)
    return best[1] if best else None


def map_remedies(errs, root=None):
    """stale 错误 → 出口。返回 {"exec": [动作…], "runs": [(脚本, args)…],
    "unmapped": [错误原文…]}。
    R409：EXEC 收据类批量（一次 ACL --execute 调用，执行器内部按 after 拓扑排序）；
    其余按 (脚本, args) 去重；SELF_OUTPUTS 名单漏类与无出口短语显式入 unmapped
    （人工登记类，不伪造收敛）。"""
    idx = _script_index(root)
    specs = _action_specs()
    exec_actions, runs, unmapped = [], [], []
    seen_runs = set()
    for e in errs:
        s = str(e)
        if "SELF_OUTPUTS" in s:
            unmapped.append(s)   # 名单漏登记类：须人工加名单，不属重扫
            continue
        core = _WRAPPER_RE.sub("", s.strip())
        m = _EXEC_ERR_RE.search(core)
        if m:
            act = m.group(1)
            if act in specs and act not in exec_actions:
                exec_actions.append(act)
                continue
            unmapped.append(s)   # 动作不在白名单：不编造命令，留人工
            continue
        remedy = _match_remedy(core, idx)
        if remedy is None:
            unmapped.append(s)
            continue
        key = (str(remedy[0]), tuple(remedy[1] or []))   # args 是 list，去重键须可哈希
        if key not in seen_runs:
            seen_runs.add(key)
            runs.append((str(remedy[0]), list(remedy[1] or [])))
    return {"exec": exec_actions, "runs": runs, "unmapped": unmapped}


def map_scripts(errs, root=None):
    """兼容接口：stale 错误 → 重扫脚本名列表（不含 args）。"""
    r = map_remedies(errs, root)
    out = []
    if r["exec"]:
        out.append(_exec_remedy_script(root))
    for s, _a in r["runs"]:
        if s not in out:
            out.append(s)
    return out


def _stale_errors(out_json):
    try:
        d = json.loads(out_json)
    except Exception:
        return []
    errs = []
    for e in d.get("errors") or []:
        s = str(e)
        if "陈旧" in s or "src_hash" in s:
            errs.append(s)
    return errs


def run_gate(timeout=900):
    import paths as _paths
    p = subprocess.run([sys.executable, str(_paths.eng("scripts", "cognition_gate.py")), "--json"],
                       cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return p.returncode, p.stdout or ""


def rescan_once(remedies, root=None):
    """执行出口：EXEC 批一次调用（执行器内部拓扑排序）+ 去重 (脚本, args) 各一次。
    R409-D1：不再硬编码 --write；rc 记录返回（不静默吞失败）。"""
    import paths as _paths2
    outs = []
    if remedies.get("exec"):
        script = _exec_remedy_script(root)
        cmd = [sys.executable, str(_paths2.eng("scripts", script))]
        for act in remedies["exec"]:
            cmd += ["--execute", act]
        # 批超时随动作数放宽（每动作内部另有 900s 上限，这里只防挂死）
        p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=600 + 300 * len(remedies["exec"]))
        outs.append((script + " --execute x%d" % len(remedies["exec"]), p.returncode,
                     (p.stdout or "")[-200:], (p.stderr or "")[-200:]))
    for script, args in remedies.get("runs") or []:
        p = subprocess.run([sys.executable, str(_paths2.eng("scripts", script))] + list(args),
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        outs.append((script + " " + " ".join(args), p.returncode,
                     (p.stdout or "")[-200:], (p.stderr or "")[-200:]))
    return outs


def auto(max_rounds=4):
    log = []
    prev = None
    for r in range(1, max_rounds + 1):
        rc, out = run_gate()
        errs = _stale_errors(out)
        if not errs:
            log.append({"round": r, "stale": 0})
            break
        remedies = map_remedies(errs)
        entry = {"round": r, "stale": len(errs),
                 "exec": remedies["exec"],
                 "rescan": [s for s, _a in remedies["runs"]]}
        if remedies["unmapped"]:
            entry["unmapped"] = remedies["unmapped"][:4]
        if not remedies["exec"] and not remedies["runs"]:
            entry["stop"] = "无可用出口：残项属人工登记类（如遥测轮次映射），不属 rescan 职责"
            log.append(entry)
            break
        # R409 停滞检测：与上一轮陈旧集合相同 = 出口无效（疑似机制自指死锁），
        # 提前停止并报告，不空转 max_rounds。
        if prev is not None and set(errs) == prev:
            entry["stop"] = "停滞：陈旧集合与上一轮相同，出口无效（疑似自指死锁，须人工介入）"
            log.append(entry)
            break
        prev = set(errs)
        log.append(entry)
        rescan_once(remedies)
    if log and log[-1].get("stale", 0) > 0 and "stop" not in log[-1]:
        log.append({"note": "达 max_rounds=%d 仍未收敛，残项见上（不伪造收敛）" % max_rounds})
    return {"log": log}


def selftest(root=None):
    """R409 判别力自证：四个机制缺陷各有负样本；回归即红，不必等门禁发现不收敛。"""
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    # 正例：R409 实测四类陈旧文本各命中正确出口。
    r = map_remedies([
        "红形态清单陈旧：清单 src_hash 3e44 ≠ 现行 6c6d——改了判据未重扫",
        "多域元认知清单陈旧：src_hash 不等于现行语料",
        "自身健康视图陈旧：src_hash 不等于现行读数",
        "EXEC-lattice_refresh 执行层缺有效收据或输出已陈旧",
        "PORT P1 隔离副本门禁未通过：EXEC-acl_refresh 执行层缺有效收据或输出已陈旧",
        "PORT P1 隔离副本门禁未通过：多域元认知清单陈旧：src_hash 不等于现行语料",
    ], root)
    rep(r["exec"] == ["lattice_refresh", "acl_refresh"],
        "EXEC 收据类→ACL --execute 批量（含 PORT 前缀剥离）got %r" % (r["exec"],))
    runs = dict((s, tuple(a)) for s, a in r["runs"])
    rep(runs.get("negderived.py") == ("--scan",),
        "红形态→negderived --scan（非 --write）got %r" % (runs.get("negderived.py"),))
    rep(runs.get("meta_domain.py") == ("--write",),
        "多域元认知→meta_domain（非 ACL 引用抢占）got %r" % (runs.get("meta_domain.py"),))
    rep(runs.get("self_health.py") == ("--write",),
        "自身健康视图→self_health（非引用抢占）got %r" % (runs.get("self_health.py"),))
    rep(not r["unmapped"], "6 条正例全有出口（unmapped=%r）" % (r["unmapped"],))
    # 负例：人工登记类/名单漏类不编造出口（D5 不伪造收敛）。
    r2 = map_remedies([
        "注意力遥测：当前轮 R408 未登记 telemetry_round_turns 映射（无法确认本轮成本）",
        "SELF_OUTPUTS 漏登记：xxx 写入后源哈希变了",
    ], root)
    rep(not r2["exec"] and not r2["runs"] and len(r2["unmapped"]) == 2,
        "遥测轮次/SELF_OUTPUTS 类显式 unmapped（不伪造收敛）")
    # 负例：兜底扫描层也优选报告方（ACL trigger 表引用不抢占 meta_domain）。
    fidx = _scan_index(root)
    rep(fidx.get("多域元认知清单陈旧", ("?",))[0] == "meta_domain.py",
        "兜底层报告方优选（引用方不抢占）got %r" % (fidx.get("多域元认知清单陈旧"),))
    # 负例：EXEC 动作不在白名单时不编造命令。
    r3 = map_remedies(["EXEC-not_a_real_action 执行层缺有效收据或输出已陈旧"], root)
    rep(not r3["exec"] and r3["unmapped"],
        "白名单外 EXEC 动作不编造命令（入 unmapped）")
    return ok, rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--max-rounds", type=int, default=4)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for msg, passed in rows:
            print(("PASS " if passed else "FAIL ") + msg)
        print("rescan selftest %s" % ("PASS" if ok else "FAIL"))
        sys.exit(0 if ok else 1)
    if a.auto:
        r = auto(a.max_rounds)
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        rc, out = run_gate()
        errs = _stale_errors(out)
        remedies = map_remedies(errs)
        print(json.dumps({"stale": len(errs),
                          "scripts": map_scripts(errs),
                          "exec": remedies["exec"],
                          "runs": [[s, args] for s, args in remedies["runs"]],
                          "unmapped": remedies["unmapped"],
                          "errors": errs[:5]}, ensure_ascii=False, indent=1))