#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轨迹判据（TR, R154）：让"是不是在变好"成为可判定的量。

**为什么必须有这一条**：R153 实测到一件尴尬事——35 条判据里，
34 条读**当下产物**、1 条读自述日志、**0 条读历史序列**。
于是今天能判"当下对不对"，判不了"是不是在变好"。
所谓"收敛/螺旋/演进"在没有序列的情况下全是修辞：任何一轮都可以自称在改善，
因为没有上一轮的同一量可以与它对照。**闭环闭在当下，闭不到演进。**

第一性原理（判据量必须与缺陷量同量纲）：
  δ = 断言趋势（变好/收敛/恶化），而无可比序列
  π = (量名 m, 度量序列 {m_1..m_n}, 尺子 hash σ)   —— 三件齐备才可判方向
  缺 σ ⇒ 不知道两次是不是在量同一件事（判据增删、口径微调都会让数值跳动）
  缺 n≥3 ⇒ 两点连线不是趋势，是斜率巧合
  缺 m 的历史值 ⇒ 无从对照

**双尺子**（这是本轮的关键抽象）：
  sig = 判据签名哈希（criteria 的键集 + 每条 desc/universe 摘要）
        —— 量的是"口径"：判据增删/语义变更 ⇒ sig 变 ⇒ 跨 sig 的点**语义不可比**，必须分段
  src = scripts 内容哈希
        —— 量的是"实现"：同 sig 而 src 变，说明改了实现但没改口径，**可比但须声明**
  为什么不用单一哈希：只用 src，改一行注释即让全部历史不可比（荒谬，会逼人不去改）；
  只用 sig，实现漂移改变判定结果却自称口径未变（造假形态）。二者正交，各判一件事。

**序列 = 变化点序列，不是采样序列**：
  与上一条 (sig, metrics) 全同则不追加新行，只刷新"最后确认时刻"。
  理由：轨迹的意义在变化；把每次重跑都记成一点，序列会被自身观测噪声灌满，
  "点"的密度变成"我跑了几次门禁"的度量——那正是用代理量冒充物理量。
  同 host（工作区）才可比：不同项目的 WARN 数含项目相关判据，混在一条序列里等于用
  两把不同的尺子画一条曲线。故序列按 (host, sig) 分组，跨组只报"不可比"。

判定（四级）：
  T1 记录缺 sig/metrics            → ERROR（不可比的点混进序列，整段失效）
  T2 组内回归量（ERR+WARN）上升且无 note → ERROR（收敛破裂的轨迹形态）
  T3 n<3 或跨 sig                  → UNPROVEN（**不得**输出 UP/DOWN，不造假达标）
  T4 门禁的趋势字段只来自本模块      → 元部分：禁止手写趋势结论（无载体即无趋势）

用法：
  python traj.py --record            # 跑 gate --json 采快照并追加（幂等）
  python traj.py --judge             # 只读判定（毫秒级，供 gate 调用）
  python traj.py --show              # 打印序列
退出码：0 无可判回归；1 有回归（T2）或序列被污染（T1）。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
TRAJ = os.path.join("archive", ".traj.jsonl")
MIN_POINTS = 3          # 少于 3 点不判趋势：两点直线不构成趋势
# 回归量：这些量上升即"变差"。cri（判据数）与 ref/skill（容量）不是好坏量，是规模量。
REGRESS_KEYS = ("err", "warn", "sp_fail")


# ---------------------------------------------------------------- 尺子
def src_hash(root):
    """实现哈希：scripts/*.py 内容。"""
    h = hashlib.sha256()
    d = ENG
    if not os.path.isdir(d):
        return ""
    for n in sorted(os.listdir(d)):
        if n.endswith(".py"):
            h.update(n.encode("utf-8"))
            h.update(io.open(os.path.join(d, n), "rb").read())
    return h.hexdigest()[:16]


def sig_hash(root):
    """口径哈希：判据签名（键集 + desc + universe 类别），不含实现。

    这是"我们在量同一件事吗"的判据：判据增删、desc 改口径、universe 换 kind，
    都会改变"什么算缺陷"，于是历史点与新点语义不可比。
    实现细节（改一行循环、换个变量名）不改变口径，故不进 sig —— 否则尺子过敏，
    会逼人攒着改动不改，反而让口径漂移无人管。
    """
    p = str(paths.eng("archive", ".criteria-index.json"))
    if not os.path.exists(p):
        return ""
    idx = json.loads(io.open(p, encoding="utf-8").read())
    h = hashlib.sha256()
    for k in sorted((idx.get("criteria") or {})):
        v = idx["criteria"][k] or {}
        us = v.get("universe") or {}
        h.update(("%s|%s|%s|%s" % (k, v.get("desc", ""), us.get("role", ""),
                                   us.get("kind", ""))).encode("utf-8"))
    return h.hexdigest()[:16]


def host_of(project):
    """工作区标识：路径的短哈希。用于分组——跨工作区的数不可比。"""
    if not project:
        return "none"
    p = os.path.normpath(os.path.abspath(project)).lower().replace("\\", "/")
    return hashlib.sha256(p.encode("utf-8")).hexdigest()[:8]


# ---------------------------------------------------------------- 采快照
def snapshot(root, project=None):
    """跑 gate --json 取真值。只取数，不解释——判据不在采集层下结论。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, os.path.join(SCRIPT_DIR, "cognition_gate.py"), "--json"]
    if project:
        cmd += ["--project", project]
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                       timeout=300, env=env, encoding="utf-8", errors="replace")
    out = (p.stdout or "").strip()
    # gate --json 输出是纯 JSON；若被日志污染，取最后一段完整 JSON
    d = None
    try:
        d = json.loads(out)
    except Exception:
        i = out.find("{")
        if i >= 0:
            try:
                d = json.loads(out[i:])
            except Exception:
                d = None
    if d is None:
        return None, "gate 输出不可解析（exit=%s）" % p.returncode
    b = d.get("budget") or {}
    sp = os.path.join(root, "archive", ".specimens-state.json")
    sp_ok, sp_n, sp_fail = None, None, None
    if os.path.exists(sp):
        st = json.loads(io.open(sp, encoding="utf-8").read())
        sp_ok, sp_n = st.get("passed"), st.get("total")
        sp_fail = len(st.get("failed") or [])
    # **观测者效应**：check_trajectory 自己会产生一条"轨迹与实现脱钩"的 WARN，
    # 它随"测量时机"变化（先跑 gate 再记点，就必然报），不是系统状态。
    # 若把它计进回归量，一个判据的输出就进入了它自己测量的量 —— 实测表现：
    # record 时 warn=38，紧接着再跑 gate 又是 37，TR 把自己的告警判成了回归。
    # 判据量必须与缺陷量对齐：脱钩是"测量与实现的时间差"，不是"系统变差"。
    _all_w = d.get("warnings") or []
    _self_w = [w for w in _all_w if w.startswith("轨迹与实现脱钩")]
    # 同族的第二大自指源：check_trajectory 判红时**它自己**给 gate 贡献一条 error
    # （"轨迹序列被污染"/"轨迹回归"），下一次采点就把这条算成"系统 err +1"，
    # 于是 TR 用自己上一次的判断证明"系统在变坏"。excise 而不隐藏：
    # 该 error 仍出现在 gate 输出与退出码里（该阻断的照样阻断），只是不进轨迹统计。
    _all_e = d.get("errors") or []
    _self_e = [e for e in _all_e if e.startswith("轨迹")]
    m = {
        "err": len(_all_e) - len(_self_e),
        "warn": len(_all_w) - len(_self_w),
        "rc": d.get("exit_code"),
        "cri": len(d.get("matrix") or []),
        "ref": b.get("ref_total"),
        "skill": b.get("skill_load"),
        "sp_ok": sp_ok,
        "sp_n": sp_n,
        "sp_fail": sp_fail,
    }
    return m, ""


# ---------------------------------------------------------------- 写（幂等）
def load(root):
    p = os.path.join(root, TRAJ)
    if not os.path.exists(p):
        return []
    out = []
    for line in io.open(p, encoding="utf-8").read().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            out.append({"corrupt": line[:80]})
    return out


def record(root, project=None, note="", correct=None):
    if correct:
        rows = load(root)
        if not (1 <= correct <= len(rows)):
            return {"ok": False, "why": "更正目标行号越界（共 %d 行）" % len(rows)}
        ent = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "host": host_of(project),
               "sig": sig_hash(root), "src": src_hash(root),
               "correct": correct, "why": note or "（未说明理由）"}
        with io.open(os.path.join(root, TRAJ), "a", encoding="utf-8") as f:
            f.write(json.dumps(ent, ensure_ascii=False) + "\n")
        _n = len([r for r in rows
                  if r.get("host") == ent["host"] and not isinstance(r.get("correct"), int)])
        return {"ok": True, "appended": True, "corrected": correct, "n": _n - 1,
                "why": "已追加更正条目（不改写历史行），第 %d 点不参与判定" % correct}
    m, why = snapshot(root, project)
    if m is None:
        return {"ok": False, "why": why}
    sig, src = sig_hash(root), src_hash(root)
    host = host_of(project)
    rows = load(root)
    cur = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "host": host,
           "sig": sig, "src": src, "m": m, "note": note}
    # 变化点序列：与**上一条**全同（host+sig+metrics）⇒ 只刷新时刻，不追加。
    # 只认末行：若中间被别的段隔开，再"回退到旧状态"是新状态变化，必须追加新点，
    # 否则会改写历史时刻、让序列时序自相矛盾（轨迹载体必须 append-only 语义）。
    same = rows[-1] if rows and rows[-1].get("host") == host and rows[-1].get("sig") == sig else None
    if same and same.get("m") == m:
        # 重写该行的 t/src（"同一状态最后确认时刻"），文件其余不动
        same["t"] = cur["t"]
        same["src"] = src
        if note:
            same["note"] = note
        _rewrite(root, rows)
        return {"ok": True, "appended": False, "why": "状态未变，仅刷新确认时刻",
                "n": len([r for r in rows if r.get("host") == host])}
    with io.open(os.path.join(root, TRAJ), "a", encoding="utf-8") as f:
        f.write(json.dumps(cur, ensure_ascii=False) + "\n")
    return {"ok": True, "appended": True, "n": len([r for r in rows if r.get("host") == host]) + 1,
            "m": m}


def _rewrite(root, rows):
    p = os.path.join(root, TRAJ)
    with io.open(p, "w", encoding="utf-8") as f:
        for r in rows:
            if r.get("corrupt"):
                continue
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- 判
def judge(root, project=None):
    """只读判定。返回 {verdict, why, n, seg, cur}。"""
    rows = load(root)
    host = host_of(project)
    res = {"verdict": "UNPROVEN", "why": "", "n": 0, "segments": 0,
           "cur": {"sig": sig_hash(root), "src": src_hash(root), "host": host}}
    if not rows:
        res["why"] = "无轨迹载体（archive/.traj.jsonl 缺失或空）—— 趋势无载体，只报 UNPROVEN"
        return res
    # ---- 更正条目（append-only 的唯一正确修订方式）----
    # 不改写历史行，而是追加一条 {"correct": <1-based 行号>, "why": ...}，
    # 判读时排除被更正的行，并**报出被排除的条数**（排除必须报数，否则等于缩小射程换全绿）。
    # 为什么必须有这条通道：轨迹点会有"测量错误"（实测第 4 点 warn=38 系观测者效应），
    # 若没有合法更正手段，人只有两个选择——改写历史（毁掉 append-only）或放任错误永久污染
    # 趋势（让判据永远报回归）。二者都是坏答案。
    corr = {}
    for i, r in enumerate(rows):
        c = r.get("correct")
        if isinstance(c, int) and c >= 1:
            corr[c - 1] = r.get("why") or ""
    if corr:
        res["corrected"] = sorted(k + 1 for k in corr)
        # 更正条目**自身**也是非数据行：它没有 metrics，必须一起排除，
        # 否则 T1 会把更正指令当成"缺 metrics 的污染点"（首跑实测就这样判了 DIRTY）。
        rows = [r for i, r in enumerate(rows)
                if i not in corr and not isinstance(r.get("correct"), int)]

    # T1 污染：缺 sig / 缺 metrics 的行使整段不可比
    dirty = [i for i, r in enumerate(rows)
             if r.get("corrupt") or not r.get("sig") or not isinstance(r.get("m"), dict)]
    if dirty:
        res["verdict"] = "DIRTY"
        res["why"] = "T1 序列被污染：第 %s 行缺 sig/metrics（不可比的点混入，整段趋势失效）" % (
            ",".join(str(i + 1) for i in dirty[:5]))
        return res
    # 分组：同 host 才可比。
    # host="none" 是**未区分工作区的全局序列**（单 skill 自检/CI 场景），
    # 本 host 无点时可用它，但必须**声明用的是什么序列**——否则"跨工作区的数"
    # 会冒充"本工作区的数"，那是两把尺子画一条曲线。
    grp = [r for r in rows if r.get("host") == host]
    res["scope"] = "host"
    if not grp:
        grp = [r for r in rows if r.get("host") == "none"]
        res["scope"] = "global(host=none)" if grp else "empty"
    res["n"] = len(grp)
    if not grp:
        res["why"] = "本工作区（host=%s）无轨迹点（其它工作区的点不参与比较）" % host
        return res
    # 分段：同 sig 连续段
    segs, cur = [], [grp[0]]
    for r in grp[1:]:
        if r.get("sig") == cur[-1].get("sig"):
            cur.append(r)
        else:
            segs.append(cur)
            cur = [r]
    segs.append(cur)
    res["segments"] = len(segs)
    tail = segs[-1]
    res["tail_n"] = len(tail)
    # T2 段内回归：ERR+WARN 上升且无 note
    bad = []
    for s in segs:
        for a, b in zip(s, s[1:]):
            for k in REGRESS_KEYS:
                va, vb = (a["m"].get(k), b["m"].get(k))
                if isinstance(va, int) and isinstance(vb, int) and vb > va and not b.get("note"):
                    bad.append("%s %d→%d（%s）" % (k, va, vb, b.get("t", "?")))
    if bad:
        res["verdict"] = "REGRESS"
        res["why"] = "T2 段内回归量上升且未登记理由：%s" % "；".join(bad[:4])
        return res
    # T3 趋势可判性
    if len(tail) < MIN_POINTS:
        res["verdict"] = "UNPROVEN"
        res["why"] = ("T3 末段仅 %d 点（< %d）：趋势不可判。比例为 %d 段 × 段内 %s 点；"
                      "跨 sig 的点语义不可比，只能报'段内状态'不能报'方向'"
                      % (len(tail), MIN_POINTS, len(segs),
                         "/".join(str(len(s)) for s in segs)))
        return res
    # 可判：给出方向（段内首末对比，同尺子）
    a, b = tail[0]["m"], tail[-1]["m"]
    delta = {k: (b.get(k) - a.get(k)) for k in REGRESS_KEYS
             if isinstance(a.get(k), int) and isinstance(b.get(k), int)}
    if not delta:
        # 有 3 点、同尺子，但回归量全是 None（例如样本从未跑）——仍不可判方向。
        # 缺量不许插值、不许当 0：这正是"用代理量冒充物理量"的入口。
        res["verdict"] = "UNPROVEN"
        res["why"] = "T3 末段 %d 点同尺子，但回归量全为 None（未采集）——方向不可判" % len(tail)
        return res
    res["verdict"] = "OK" if all(v <= 0 for v in delta.values()) else "FLAT_OR_WORSE"
    res["delta"] = delta
    # OK 的语义边界必须写死在输出里：它只表示"回归量未上升"，不表示"在改善"。
    # 规模量（cri/ref/skill）不在回归量内 —— 判据变多不等于变好，
    # 把"数量增长"读成"能力增长"就是 M7（PASS≠完备）的变体。
    res["why"] = ("T3 通过：末段 %d 点同尺子（序列作用域 %s），回归量变化 %s；"
                  "OK 仅表示「未上升」，不表示「在改善」（规模量不在回归量内）"
                  % (len(tail), res["scope"], delta))
    return res


def show(root, project=None):
    rows = load(root)
    host = host_of(project)
    print("轨迹序列（host=%s）：共 %d 行" % (host, len(rows)))
    for i, r in enumerate(rows):
        mark = "*" if r.get("host") == host else " "
        m = r.get("m") or {}
        print("  %s %2d %s sig=%s src=%s err=%s warn=%s cri=%s ref=%s skill=%s sp=%s/%s %s"
              % (mark, i + 1, r.get("t", "?"), r.get("sig", "-"), r.get("src", "-"),
                 m.get("err"), m.get("warn"), m.get("cri"), m.get("ref"),
                 m.get("skill"), m.get("sp_ok"), m.get("sp_n"),
                 ("note:" + r["note"]) if r.get("note") else ""))
    j = judge(root, project)
    print("裁定：%s —— %s" % (j["verdict"], j["why"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--project", default=None)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--note", default="")
    ap.add_argument("--correct", type=int, default=None,
                    help="更正第 N 行（1-based）：追加更正条目，不参与判定")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.record:
        r = record(a.root, a.project, a.note, a.correct)
        print(json.dumps(r, ensure_ascii=False) if a.json else
              ("追加%s：%s（本工作区 %s 点）" % ("新点" if r.get("appended") else "无变化",
                                          r.get("why", ""), r.get("n"))))
        return 0 if r.get("ok") else 1
    if a.show:
        show(a.root, a.project)
        return 0
    j = judge(a.root, a.project)
    if a.json:
        print(json.dumps(j, ensure_ascii=False, indent=1))
    else:
        print("轨迹判据（TR）：%s —— %s" % (j["verdict"], j["why"]))
    return 1 if j["verdict"] in ("REGRESS", "DIRTY") else 0


if __name__ == "__main__":
    sys.exit(main())
