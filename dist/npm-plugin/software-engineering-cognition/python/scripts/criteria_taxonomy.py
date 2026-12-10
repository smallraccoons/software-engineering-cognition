#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据分类学体检器（R45）：判据量＝「判据是否落在(信息对象×关系)单元且层间流向合法」。

不是关键词表：分类定义来自 archive/.criteria-index.json（声明式索引），
本脚本只做三类结构检查 + 一类结构根因检查：
  1. orphan    ：gate 里的 check_* 函数 / state.policy 键未登记进索引 → 词表实例冒充规则
  2. stale     ：索引登记的函数/键在代码中已不存在 → 复述漂移(M-05)
  3. cross_layer：judge=AUTO 且 to 含 formal → 元规则层代判治理层（硬判红）
  4. self_ref  ：台账目录 ⊂ 容量统计域 → 治理动作推高被治理总量（结构根因 WARN）
  5. tension   ：no_auto_promote 与 auto_promotion_* 字面共存 → 语义张力 WARN（C-45 未正名）
  6. consumerless：登记判据在 gate 主流程无调用点 → 消费层缺失 WARN（S0 提级 M-13）

用法：python criteria_taxonomy.py [--root <dir>] [--json]
退出码：0 体检位（WARN 不阻断，升硬门禁属 R2）；cross_layer 存在时 1（这是硬护栏，非 G31）。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import os, re, sys, json, argparse, io
try:
    from srcset import iter_sources as _iter_sources
except ImportError:  # 以文件方式被加载时（gate importlib）
    import importlib.util as _iu
    import os as _o
    _sp = _iu.spec_from_file_location(
        "srcset", _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "srcset.py"))
    _m = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(_m)
    _iter_sources = _m.iter_sources


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))


def load_index(root):
    p = str(paths.eng("archive", ".criteria-index.json"))
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


def check(root):
    idx = load_index(root)
    findings = {"orphan": [], "stale": [], "consumerless": [],
                "cross_layer": [], "self_ref": [], "tension": [],
                "invalid_cell": [], "sv": {}, "invariants": {}, "tamper": {}}

    # --- 1/2. gate 函数与索引对照 ---
    # R163：R161 的 AST 迁移器把 `os.path.join(root,'scripts','cognition_gate.py')`
    # 换成了 `io.open(ENG)`——**丢掉了相对路径部分，把引擎根目录当文件打开**。
    # 于是 CT 判据整体抛 Permission denied/IsADirectoryError 并被 except 吞成
    # "扫描器不可执行"，**它就不再判任何事了**，行里仍显示"通过"。
    gate_src = io.open(os.path.join(ENG, "scripts", "cognition_gate.py"),
                       encoding="utf-8").read()
    # R155 射程修正：判据的**全集**不止门禁内函数。独立执行器（index_audit / cogledger /
    # specimes 等）里的 check_* 同样是判据，只从 gate 抽函数名，会把"登记在别的文件"
    # 一律判成"索引失效"——与 SC 只扫 gate 是同一个射程缺陷的两面。
    # 键的形态：gate 内用裸名（兼容历史 40 条登记），其它文件用 `file#fn`（同名不同物必须可区分：
    # cogledger.check_scope 与 gate.check_scope 语义完全不同，压成同名即 R154 修过的
    # "机读键冲突"复发）。
    actual_funcs = set()
    _excl = []
    # R163：原为 `os.path.join(root,"scripts")`，R161 迁移成 `ENG` ——同样丢了
    # `scripts` 一层。后果不是报错，是**actual_funcs 收集到空集**：于是索引里
    # 每一条登记判据都被判"已失效"（69 条），而 CT 行仍显示"通过"。
    # 这是"层级丢失"比"路径错误"更坏的地方：路径错会崩，层级丢会静默判错。
    _sd = os.path.join(ENG, "scripts")
    _srcs, _snap = _iter_sources(_sd)
    findings["excluded_snapshot"] = _snap
    for _n in _srcs:
        try:
            _src = io.open(os.path.join(_sd, _n), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for _f in re.findall(r"^def\s+(check_[A-Za-z0-9_]+)\s*\(", _src, re.M):
            # `check` 是模块级**聚合入口**（跑全部判据），不是判据本身。
            # 排除它，但报数（R154 N-94：任何排除都必须报出被排除的条数，
            # 否则"排除"与"缺陷消失"在输出上无法区分）。
            if _f == "check":
                _excl.append("%s" % _n)
                continue
            actual_funcs.add(_f if _n == "cognition_gate.py" else "%s#%s" % (_n, _f))
    declared = set(idx["criteria"].keys())
    findings["excluded_entry"] = [{"file": n, "why": "模块级聚合入口 check()，非判据"} for n in _excl]
    for fn in sorted(actual_funcs - declared):
        findings["orphan"].append({"kind": "gate_function", "name": fn})
    for fn in sorted(declared - actual_funcs):
        findings["stale"].append({"kind": "gate_function", "name": fn})

    # --- M-13 消费层母规则（S0 提级）：登记的判据须在 gate 主流程有调用点 ---
    # 缺陷量 = "判据登记后无消费边"，不是"判据文本存在"。
    # 旧体系靠人工记得补 consumer（ thermometer），故同类缺陷反复复发。
    # 调用点判据：在 gate 正文出现 `name(` 且不在 `def name(` 定义行。
    body_lines = [ln for ln in gate_src.splitlines()
                  if not re.match(r"^\s*def\s+", ln)]
    gate_body = "\n".join(body_lines)
    for fn in sorted(declared & actual_funcs):
        if "#" in fn:
            # 独立执行器形态：消费点是它自己的 __main__ 或被其它脚本调用，
            # 不要求在 gate 主流程有调用点（否则等于要求所有判据都进同一个函数）。
            continue
        if not re.search(r"\b" + re.escape(fn) + r"\s*\(", gate_body):
            findings["consumerless"].append(
                {"kind": "gate_function", "name": fn,
                 "note": "判据已登记但 gate 主流程无调用点（M-13 消费层缺失）"})

    # --- policy 键与索引对照 ---
    state = json.load(io.open(os.path.join(root, "state.json"), encoding="utf-8"))
    actual_pol = set(state.get("policy", {}).keys())
    declared_pol = set(idx["policies"].keys())
    for k in sorted(actual_pol - declared_pol):
        findings["orphan"].append({"kind": "policy", "name": k})
    for k in sorted(declared_pol - actual_pol):
        findings["stale"].append({"kind": "policy", "name": k})

    # --- 3. 层越界：AUTO 不可达 formal（R41 硬护栏的独立复证） ---
    for t in state.get("transitions", []):
        if str(t.get("judge", "")).upper() == "AUTO" and "formal" in str(t.get("to", "")):
            findings["cross_layer"].append({"from": t.get("from"), "to": t.get("to"), "judge": "AUTO"})

    # --- 4. 语义张力（R49 从"键名字面"升级为"作用域实测"）---
    # 旧判据只看两键共存 → 即使值里已写清作用域仍误报（A1 名单守卫缺陷）。
    # 新判据读值：no_auto_promote 须显式声明 formal-only 作用域，否则才算张力未解。
    noauto = str(state.get("policy", {}).get("no_auto_promote", ""))
    scoped = "formal" in noauto and ("作用域" in noauto or "scope" in noauto.lower())
    if "no_auto_promote" in actual_pol and any(k.startswith("auto_promotion") for k in actual_pol) and not scoped:
        findings["tension"].append({"keys": ["no_auto_promote", "auto_promotion_*"],
                                    "note": "作用域未显式标注(formal vs evaluation)；R49 前待正名"})

    # --- 5. 结构根因（R49 从"配置声明"升级为"物理实测"）---
    # 旧判据只读索引 self_reference_expect 布尔 → 台账真值已外置仍误报（声明驱动）。
    # 新判据实测治理账本：若三本台账真值已迁出容量统计域且守恒，则自激根因已除。
    s = idx["structural"]
    externalized = False
    if s.get("self_reference_expect"):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import ledger_paths as _lp
            _w, _c, _ok, _d = _lp.conservation(root)
            externalized = (_ok is True)  # 治理账本存在且逐本守恒 = 真值已外置
        except Exception:
            externalized = False
        finally:
            try:
                sys.path.remove(os.path.dirname(os.path.abspath(__file__)))
            except ValueError:
                pass
    if s.get("self_reference_expect") and not externalized:
        findings["self_ref"].append({"ledger_dir": s["ledger_dir"], "capacity_glob": s["capacity_glob"],
                                     "note": "g 含治理写入自身 → floor(B/g)=0 为结构性必然(R43)；治理外置未守恒"})

    # --- 7. S/V 两维与复合保型（R151 P1-a/P1-c，消费自 criteria_sv） ---
    # 为什么必须在这里消费：登记了没人用 = A2 触发≠消费，等于没登记。
    sv = {"count": 0, "undetermined": [], "param": [], "delegate": [], "shapes": {},
          "normalize_idempotent": None}
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import criteria_sv as _sv
        d = _sv.extract(root)
        sv["count"] = len(d)
        sv["undetermined"] = [k for k, v in d.items() if not v["scope"]]
        sv["param"] = [k for k, v in d.items() if v["scope_from"] == "ast:param"]
        sv["delegate"] = [k for k, v in d.items() if v["scope_from"] == "ast:delegate"]
        for v in d.values():
            sv["shapes"][v["value"]] = sv["shapes"].get(v["value"], 0) + 1
        sv["normalize_idempotent"] = _sv.selftest_normalize()[0]
    except Exception as _e:
        sv["error"] = str(_e)[:100]
    findings["sv"] = sv

    # --- 8. 守恒/不变式登记（判据级 CONSERVE 维的载体；R151 P1-b 修射程） ---
    inv = idx.get("invariants", [])
    for it in inv:
        cell = it.get("cell")
        if not (isinstance(cell, list) and len(cell) == 2
                    and cell[0] in idx["objects"] and cell[1] in idx["relations"]):
            findings["invalid_cell"].append({"section": "invariants",
                                             "name": it.get("name"), "cell": cell})
    findings["invariants"] = {"count": len(inv),
                              "r_dims": sorted({it["cell"][1] for it in inv
                                                if isinstance(it.get("cell"), list) and len(it["cell"]) == 2})}

    # --- 9. 完整性改判据：append-only 链锚，不再依赖"自报基线"（R153） ---
    # 基线是迁移时自己写下的快照，合法追加不更新它 ⇒ 必然失真（判据测失效参照物）。
    # 链锚取代它：每次追加记 (prev_len, prev_sha, post_len, post_sha)，
    # 完整性 = 前缀 sha 仍等于锚 且 相邻锚首尾相连。**不需要任何自报数值**。
    chain, cdet, cbad = None, {}, []
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ledger_paths as _lp2
        chain, cdet = _lp2.chain_status(root)
        cbad = cdet.get("bad") or []
        tamper, tbad = _lp2.tamper_status(root)     # 旧判据保留：只报事实不判红
    except Exception as e:
        cbad = ["不可执行:%s" % str(e)[:60]]
        tamper, tbad = None, []
    findings["tamper"] = {"tamper": tamper, "books": tbad,
                          "chain_ok": chain, "chain": cdet, "chain_bad": cbad}

    # --- 单元合法性自检：索引自身的 cell 必须在 O×R 内 ---
    O, R = set(idx["objects"]), set(idx["relations"])
    invalid = []
    for section in ("criteria", "policies", "scripts"):
        for name, v in idx[section].items():
            cell = v["cell"] if isinstance(v, dict) and "cell" in v else v
            if not (isinstance(cell, list) and len(cell) == 2 and cell[0] in O and cell[1] in R):
                invalid.append({"section": section, "name": name, "cell": cell})
    findings["invalid_cell"] = invalid + findings.get("invalid_cell", [])
    return findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    f = check(a.root)
    if a.json:
        print(json.dumps(f, ensure_ascii=False, indent=2))
    else:
        print("判据分类学体检（R45）：")
        for k, v in f.items():
            if not isinstance(v, list):
                print("  %-12s %s" % (k, json.dumps(v, ensure_ascii=False)[:300]))
                continue
            print("  %-12s %d 项" % (k, len(v)))
            for item in v[:6]:
                print("    - %s" % json.dumps(item, ensure_ascii=False))
    # 只有 cross_layer 与 invalid_cell 是硬判红；其余为体检位 WARN（升门禁属 R2）
    return 1 if (f["cross_layer"] or f["invalid_cell"]) else 0


if __name__ == "__main__":
    sys.exit(main())
