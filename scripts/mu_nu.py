#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""μ / ν 算子与两条真实判据（R151 P2）。

**为什么必须补这两个算子**：插件 29 条判据对 μ、ν 的覆盖是 0/29、0/29。
于是所有"终将到达"（liveness）与"永不违反"（safety）类规范只能靠文字纪律 + 人工，
这是 `不造假达标 / fail-closed / 不静默` 反复复发的**算式根因**（45 §8.6）。

**为什么不是玩具**：两个算子各自承载一条单步判据**抓不到**的判据——

  判据 M（μ · 可达性）：`Reach = μX. {init} ∪ post(X)`。缺陷量 = "数据里有对象处在
    不可达状态"（声明了状态却无入口边）。单步判据只看每条边合法，看不见整体不可达。

  判据 N（ν · 最大不变集）：`Inv = νX. {s | safe(s) ∧ post(s) ⊆ X}`。
    缺陷量 = "存在一条绕过 MANUAL 的路径进入 formal*"。单步判据只查"这条边 judge 是否 AUTO"，
    看不见"同一对状态同时存在 AUTO 与 MANUAL 两条边"——后者等于 MANUAL 门槛被架空。

数学依据（E1，直接复用）：
  μ = 最小不动点（Knaster–Tarski，单调函数在完备格上）；ν = 最大不动点（对偶）。
  有限状态集上两者都是「迭代到不动点」，可执行、可终止（≤|S| 步）。

用法：python mu_nu.py [--json] [--check]
退出码：0 无缺口；1 有缺口（fail-closed）。
"""
import os, sys, json, argparse, io

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))


# ---------------- 逻辑算子集（R48 / WD-37）：¬ ∧ ∨ ∀ ∃ ----------------
# 为什么必须独立成可调用算子：J.Omega 只落了 μ/ν，判据说「¬∧∨∀ 仍内联在 31 条
# 判据体内，未成为可独立调用的算子集」→ J.Omega 为 PARTIAL（射程不全）。
# 这五个算子让判据体不再手写 and/or/not 内联，而调用同一套语义：判据的一致性
# 才可复算（布尔运算与量词语义单点定义，判据只引用）。
# 语义（布尔格 {False, True} 上的闭式定义，全部是纯函数，可单独 import 调用）:
#   neg(p)        ¬p                 —— 否定
#   conj(ps)      ∧ p_i              —— 合取（空集为 True，单位元）
#   disj(ps)      ∨ p_i              —— 析取（空集为 False，单位元）
#   forall(xs, P) ∀x∈xs: P(x)        —— 全称量词（空域为 True，vacuous truth）
#   exists(xs, P) ∃x∈xs: P(x)        —— 存在量词（空域为 False）
def neg(p):
    """¬p —— 逻辑否定（保持 bool 语义，不影响非布尔输入的类型判断）。"""
    return not p


def conj(ps):
    """∧ p_i —— 合取：对全部命题取 And。空集为 True（单位元，不抛错）。"""
    out = True
    for p in ps:
        out = out and bool(p)
    return out


def disj(ps):
    """∨ p_i —— 析取：对全部命题取 Or。空集为 False（单位元，不抛错）。"""
    out = False
    for p in ps:
        out = out or bool(p)
    return out


def forall(xs, pred):
    """∀ x∈xs: pred(x) —— 全称量词。空域为 True（vacuous truth）。"""
    return all(bool(pred(x)) for x in xs)


def exists(xs, pred):
    """∃ x∈xs: pred(x) —— 存在量词。空域为 False。"""
    return any(bool(pred(x)) for x in xs)


def selftest_logic_ops():
    """R48：¬∧∨∀∃ 算子集的判别力自证（每条须能失败）。"""
    checks = []
    def rep(ok, name):
        checks.append(bool(ok))
        print(("PASS" if ok else "FAIL"), name)
    rep(neg(True) is False and neg(False) is True, "¬: 否定真值表")
    rep(conj([]) is True, "∧: 空集为 True（单位元）")
    rep(conj([True, True, True]) is True, "∧: 全真为真")
    rep(conj([True, False, True]) is False, "∧: 一假即假")
    rep(disj([]) is False, "∨: 空集为 False（单位元）")
    rep(disj([False, False, True]) is True, "∨: 一真即真")
    rep(disj([False, False]) is False, "∨: 全假为假")
    rep(forall([], lambda x: x > 0) is True, "∀: 空域为真（vacuous truth）")
    rep(forall([1, 2, 3], lambda x: x > 0) is True, "∀: 全满足为真")
    rep(forall([1, 2, 3], lambda x: x > 1) is False, "∀: 有反例为假")
    rep(exists([], lambda x: x > 0) is False, "∃: 空域为假")
    rep(exists([1, 2, 3], lambda x: x == 2) is True, "∃: 有满足为真")
    rep(exists([1, 2, 3], lambda x: x > 5) is False, "∃: 无满足为假")
    return 0 if all(checks) else 1


# ---------------- 两个算子（最小实现，只依赖有限集） ----------------
def mu(step, init, max_iter=1000):
    """最小不动点：从 init 出发反复取 step 的并，直到不再增长。

    单调性由 step 保证（step(X) ⊇ X）；有限集上必然在 ≤|U| 步收敛。
    返回 (X, iters)；iters 达到 max_iter 仍未收敛则抛错（fail-closed，不静默截断）。
    """
    X = set(init)
    for i in range(1, max_iter + 1):
        Y = X | set(step(X))
        if Y == X:
            return X, i
        X = Y
    raise RuntimeError("μ 未收敛：%d 步内仍有增长（状态集非有限或 step 非单调）" % max_iter)


def nu(states, safe, post, max_iter=1000):
    """最大不动点：从全集出发反复删去"不安全"或"有后继跑出集合"的状态。

    νX. {s | safe(s) ∧ post(s) ⊆ X}。有限集上必然收敛。
    """
    X = set(states)
    for i in range(1, max_iter + 1):
        Y = {s for s in X if safe(s) and set(post({s})) <= X}
        if Y == X:
            return X, i
        X = Y
    raise RuntimeError("ν 未收敛：%d 步" % max_iter)


# ---------------- 判据 M / N ----------------
def judge_reach(state):
    """判据 M（μ）：对象所处的状态必须在可达集内。"""
    trs = state.get("transitions") or []
    succ = {}
    for t in trs:
        succ.setdefault(t.get("from"), set()).add(t.get("to"))
    starts = {t.get("from") for t in trs} - {t.get("to") for t in trs} or {"candidate"}
    reach, it = mu(lambda X: {v for s in X for v in succ.get(s, ())}, starts)
    declared = {t.get("from") for t in trs} | {t.get("to") for t in trs}
    used = {o.get("state") for o in state.get("objects") or []}
    warn = []
    for s in sorted(used - reach):
        warn.append("状态「%s」有 %d 个对象，但无迁移边可达（声明了进不去；μ %d 步）"
                    % (s, sum(1 for o in state.get("objects") or [] if o.get("state") == s), it))
    unentered = sorted(declared - reach)
    # 分级理由（M1）：缺陷量是"状态机声明与数据不一致"，两种成因——声明缺边（欠账）
    # 或数据错标（作弊）。数据不可区分 → WARN，不冒充已证伪。
    return {"mu_iters": it, "reachable": sorted(reach), "start": sorted(starts),
            "warns": warn, "unreachable_declared": unentered}


def judge_inv(state):
    """判据 N（ν）：formal* 状态只能在"所有入边均为 MANUAL"处被到达。

    safe(s) = s 是 formal* ⇒ 进入 s 的每条边 judge 均为 MANUAL（非 AUTO）。
    ν 的用处：同一个 (from,to) 若同时存在 AUTO 与 MANUAL 两条边，MAX 不变集会把它
    剔出去——这正是"同一迁移判定强度不一致、MANUAL 门槛被架空"的形式化。
    """
    trs = state.get("transitions") or []
    pred = {}
    succ = {}
    for t in trs:
        pred.setdefault(t.get("to"), []).append(t)
        succ.setdefault(t.get("from"), set()).add(t.get("to"))
    states = {t.get("from") for t in trs} | {t.get("to") for t in trs}

    def is_formal(s):
        return str(s or "").startswith("formal")

    def safe(s):
        if not is_formal(s):
            return True
        return all(str(t.get("judge", "")).upper() == "MANUAL" for t in pred.get(s, []))

    def post(X):
        return {v for s in X for v in succ.get(s, ())}

    inv, it = nu(states, safe, post)
    errs, warns = [], []
    # N2 边一致性：同一 (from,to) 同时有 AUTO 与 MANUAL 边 ⇒ MANUAL 边被 AUTO 边架空，
    # 人工门槛在结构上失效。这不是 ν 本身，但同属"路径级安全"，单步判据看不见。
    # R236/#37：只把 ACTIVE 边纳入 N2。带 status=LEGACY_*/RETIRED_* 的边是
    # 历史留痕（例 candidate→evaluation 的 LEGACY_R41 手动通道，note 明写
    # "保留作历史、与 ACTIVE 并存"），它不参与现行门槛判定。旧版不读 status，
    # 把历史边当 ACTIVE 通道 → 假报"MANUAL 门槛被绕过"。判据量对齐"现行通道"
    # 而非"表里出现过".
    pair_judges = {}
    for t in trs:
        st = str(t.get("status") or "")
        if st.startswith("LEGACY_") or st.startswith("RETIRED_"):
            continue
        pair_judges.setdefault((t.get("from"), t.get("to")), set()).add(
            str(t.get("judge", "")).upper())
    for (f, t), js in sorted(pair_judges.items()):
        if "AUTO" in js and "MANUAL" in js:
            # M1：缺陷量是"人工门槛是否被绕过"，但"双边"是否成立取决于设计意图
            # （自动放行 + 人工兜底可并存），该意图不在数据里 → 报事实，不判红。
            warns.append("迁移 %s→%s 同时登记 AUTO 与 MANUAL 边 → MANUAL 边可被 AUTO 边绕过"
                         "（是否合规取决于设计意图，须声明）" % (f, t))
    for s in sorted(states):
        if is_formal(s) and s not in inv:
            edge_judges = {str(t.get("judge", "")).upper() for t in pred.get(s, [])}
            if "AUTO" in edge_judges and "MANUAL" in edge_judges:
                errs.append("状态「%s」同时存在 AUTO 与 MANUAL 入边 → MANUAL 门槛可被绕过（ν %d 步）"
                            % (s, it))
            elif "AUTO" in edge_judges:
                errs.append("状态「%s」存在 AUTO 入边 → 未经人工裁定即可进入（ν %d 步）" % (s, it))
            else:
                errs.append("状态「%s」不在最大不变集内（ν %d 步）" % (s, it))
    return {"nu_iters": it, "invariant": sorted(inv), "errors": errs, "warns": warns}


def _regular_step(q, symbol):
    """正则安全性质 DFA：状态 0=未见评估门，1=已见评估门，2=坏前缀接受态。

    字母表类别：evaluation（进入评估态）/ formal（进入 formal*）/ other。
    接受态 2 = 已在经过评估之前看到 formal；进入 1 后其余输入保持已见。
    """
    if q == 2:
        return 2
    if q == 1:
        return 1
    if symbol == "evaluation":
        return 1
    if symbol == "formal":
        return 2
    return 0


def _regular_symbol(state_name):
    s = str(state_name or "")
    if s.startswith("formal"):
        return "formal"
    if "evaluation" in s:
        return "evaluation"
    return "other"


def judge_regular_path(state):
    """J.Phi regular 的真实载体（R372）：FA 乘积图上检查「formal 之前必先 evaluation」。

    这不是计数/safety 的换名：缺陷语言是受限的**有限前缀**（正则语言），由显式 DFA
    接受坏前缀，再与迁移图做乘积可达性搜索；证据保存最短坏路径。检查对象是
    state.json 的声明迁移图，不是散文。依赖 formal* 状态与 evaluation 评估态的现约。
    """
    trs = state.get("transitions") or []
    succ, indeg = {}, set()
    for t in trs:
        a, b = t.get("from"), t.get("to")
        succ.setdefault(a, []).append((b, t))
        indeg.add(b)
    starts = {t.get("from") for t in trs} - indeg or {"candidate"}
    queue, seen, errors = [], set(), []
    for s in sorted(starts):
        q = _regular_step(0, _regular_symbol(s))
        cfg = (s, q)
        if cfg not in seen:
            seen.add(cfg); queue.append((cfg, [s]))
    while queue:
        (u, q), path = queue.pop(0)
        if q == 2:
            errors.append("状态正则性质违例：路径 %s 在进入 evaluation 之前到达 formal（DFA 坏前缀接受）"
                          % "→".join(path))
            continue
        for v, _t in succ.get(u, []):
            q2 = _regular_step(q, _regular_symbol(v))
            cfg = (v, q2)
            if cfg not in seen:
                seen.add(cfg); queue.append((cfg, path + [v]))
    return {"regular_errors": errors, "configs_explored": len(seen),
            "start": sorted(starts), "dfa_states": [0, 1, 2],
            "accepting_bad_prefix": [2]}


def judge_normalize_idem():
    """判据 M'（μ on N）：归一函子 N 的幂等 N∘N=N，按输入**类型**穷举而非抽样。

    N 只依赖返回值的类型结构，故输入域是有限类型集：{None, list, tuple(2), tuple(3),
    tuple(1), bool, scalar}。对每个类型取代表元与边界样本，做 N(N(x))==N(x)。
    """
    sys.path.insert(0, SCRIPT_DIR)
    import criteria_sv as _sv
    N = _sv.normalize
    samples = [None, [], ["a"], (["a"], []), (["a"], ["b"]),
               (["a"], ["b"], {"k": 1}), (["a"],), bool(1), bool(0), "x", 0]
    bad = []
    for x in samples:
        a, b = N(x), N(N(x))
        if a != b:
            bad.append(repr(x)[:30])
    return {"samples": len(samples), "errors": ["N 幂等失败：%s" % s for s in bad]}


def run(root):
    state = json.loads(io.open(os.path.join(root, "state.json"), encoding="utf-8").read())
    r1 = judge_reach(state)
    r2 = judge_inv(state)
    r3 = judge_normalize_idem()
    r4 = judge_regular_path(state)
    errs = r2["errors"] + r3["errors"] + r4["regular_errors"]
    warns = r1.get("warns", []) + r2.get("warns", [])
    return {"mu": r1, "nu": r2, "idem": r3, "regular": r4, "errors": errs, "warns": warns}


def selftest():
    """判据 M/N 必须能失败：可达性、不变集、N2 历史边豁免。"""
    checks = []

    def rep(ok, name):
        checks.append(bool(ok))
        print(("PASS" if ok else "FAIL"), name)

    st = {"transitions": [
        {"from": "a", "to": "b", "judge": "AUTO"},
        {"from": "b", "to": "formal", "judge": "MANUAL"},
    ], "objects": [{"state": "formal"}]}
    r = judge_reach(st)
    rep("formal" in r["reachable"], "M: 有入边则状态可达")
    unreach = {"transitions": [{"from": "a", "to": "b", "judge": "AUTO"}],
               "objects": [{"state": "formal"}]}
    rep(any("formal" in w for w in judge_reach(unreach)["warns"]),
        "M: 对象在无入边状态须报")
    r2 = judge_inv(st)
    rep(not any("formal" in e for e in r2["errors"]), "N: formal 入边全 MANUAL 则在不变集")
    bad = {"transitions": [
        {"from": "a", "to": "b", "judge": "AUTO"},
        {"from": "b", "to": "formal", "judge": "AUTO"},
    ], "objects": [{"state": "formal"}]}
    rep(any("formal" in e for e in judge_inv(bad)["errors"]),
        "N: formal 入边含 AUTO 须判红")
    # R236/#37：LEGACY 边不参与 N2 通道冲突判定。
    legacy = {"transitions": [
        {"from": "a", "to": "b", "judge": "AUTO", "status": "ACTIVE"},
        {"from": "a", "to": "b", "judge": "MANUAL", "status": "LEGACY_R41"},
    ], "objects": []}
    rep(not judge_inv(legacy)["warns"], "N2: LEGACY 边不得报 MANUAL 被绕过")
    both = {"transitions": [
        {"from": "a", "to": "b", "judge": "AUTO"},
        {"from": "a", "to": "b", "judge": "MANUAL"},
    ], "objects": []}
    rep(len(judge_inv(both)["warns"]) == 1, "N2: 双边均 ACTIVE 须报一次")
    # R372 regular 性质：DFA 坏前缀检查必须有判别力（正例不报，绕过评估报错）。
    good_regular = {"transitions": [
        {"from": "candidate", "to": "evaluation", "judge": "AUTO"},
        {"from": "evaluation", "to": "formal_l1", "judge": "MANUAL"},
    ]}
    rep(not judge_regular_path(good_regular)["regular_errors"],
        "REGULAR: 先 evaluation 后 formal 的正则不判违例")
    bad_regular = {"transitions": [
        {"from": "candidate", "to": "other", "judge": "AUTO"},
        {"from": "other", "to": "formal_l1", "judge": "MANUAL"},
    ]}
    br = judge_regular_path(bad_regular)
    rep(any("evaluation" in e and "formal" in e for e in br["regular_errors"]),
        "REGULAR: 绕过 evaluation 到达 formal 的最短坏路径被抓")
    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--selftest-logic", action="store_true",
                    help="只跑 ¬∧∨∀∃ 算子集自证（R48/WD-37）")
    a = ap.parse_args()
    if a.selftest_logic:
        return selftest_logic_ops()
    if a.selftest:
        rc = selftest()
        rc2 = selftest_logic_ops()
        return rc or rc2
    r = run(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("μ/ν 算子判据（R151 P2）：")
        print("  μ 可达（%d 步）：可达=%s；无入口声明状态=%s"
              % (r["mu"]["mu_iters"], ",".join(r["mu"]["reachable"]),
                 ",".join(r["mu"]["unreachable_declared"]) or "无"))
        print("  ν 不变集（%d 步）：%s" % (r["nu"]["nu_iters"], ",".join(r["nu"]["invariant"])))
        print("  N 幂等（%d 样本）：%s" % (r["idem"]["samples"],
                                    "成立" if not r["idem"]["errors"] else "失败"))
        for e in r.get("warns", []):
            print("  ~ " + e)
        for e in r["errors"]:
            print("  ! " + e)
    return 0 if not r["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
