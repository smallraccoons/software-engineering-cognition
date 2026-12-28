#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底座契约 E1–E5 的结构体检（R189）。

判什么：契约是否从"一纸声明"变成"可被消费的底座"——
  ① 契约文件在场、可解析、role=config（禁程序写）；
  ② E1–E5 每条都有定义 + 现插件消费载体，且载体路径可解析；
  ③ 8 月吸收项（A2 extras）每条有 origin + existing_carrier；
  ④ interface_declaration 三层 carrier 可解析（身份声明不落空）。

不判什么（META/MANUAL，诚实留白）：
  - 契约是否真的在运转（那是 self_awareness.py 的三层对账 + 人的裁定）；
  - 映射的语义真伪（写 E4 就真做 E4？机器只能查载体在不在）；
  - skill 身份是否恰当（取向决策，属人）。

第一性：缺陷量 = "契约声明了但无消费载体/载体不可解析"，
不是"文档写了多少字"。故本脚本只查结构与可解析性，不数篇幅。

用法：
  python essence_contract.py --audit [--json]      # 结构体检
  python essence_contract.py --selftest            # 自证（含负例）
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTRACT_REL = "archive/.essence-contract.json"
E_KEYS = ("E1", "E2", "E3", "E4", "E5")
REQUIRED_E_FIELDS = ("name", "definition", "machine_checkable", "criterion")
REQUIRED_EXTRA_FIELDS = ("id", "name", "origin", "mechanism", "existing_carrier", "status")


def _is_fresh(root):
    """R492：fresh 探针（懒导入 bootstrap；失败回落 False 不误降级）。"""
    try:
        import bootstrap as _bs
        return _bs.is_fresh(root)
    except Exception:
        return False


def _load(root: Path):
    p = Path(root) / CONTRACT_REL
    if not p.exists():
        return None, ["契约文件缺失：%s" % CONTRACT_REL]
    try:
        d = json.loads(io.open(str(p), encoding="utf-8").read())
    except Exception as exc:  # noqa: BLE001
        return None, ["契约不可解析：%s" % str(exc)[:80]]
    return d, []


def _resolve_carrier(root: Path, text: str):
    """载体串是否至少有一个可解析的本地路径/符号。

    判据是"可定位"，不是"存在即真"——criterion 里可混脚本名、判据名、
    references 编号，取其中形如路径或 .py/.md/.json 的 token 做存在性检查。
    """
    import re
    toks = re.findall(r"[A-Za-z0-9_./-]+\.(?:py|md|json)", text or "")
    if not toks:
        return None  # 无路径 token：不判红，交人工语义层
    checks = []
    # R189 修：载体分散在 root/archive、root/references、root/scripts 三个作用域，
    # 首版只查 root 与 scripts，导致 archive/.rules.json（E3 真实载体）被误报不可解析。
    # 这是 R146「单文件代表全集」同族的射程错位——判据量对了（载体可定位），
    # 作用域没对齐（少扫两个目录）。修法＝把全集列全，不放宽"存在即通过"。
    for t in toks:
        # R189 二次收敛：lstrip("./") 会把隐藏文件的身份点也剥掉
        # （.rules.json → rules.json），于是载体明明存在却报不可解析。
        # 只剥显式的 "./" 相对前缀，保留前导点——点是文件名的一部分，不是噪声。
        t = t[2:] if t.startswith("./") else t
        candidates = [
            Path(root) / t,
            Path(root) / "archive" / t,
            Path(root) / "references" / t,
            Path(root) / "scripts" / t,
            HERE / Path(t).name,
        ]
        checks.append(any(c.exists() for c in candidates))
    return all(checks) if checks else None


def audit(root: Path | str = ROOT):
    root = Path(root)
    errs, warns, rows = [], [], []
    d, load_err = _load(root)
    if load_err:
        # R492：契约「尚未生成」（fresh）＝观察项，不是缺陷；存在但不可解析仍硬判。
        if not (Path(root) / CONTRACT_REL).exists() and _is_fresh(root):
            return {"ok": False, "errs": [],
                    "warns": warns + ["契约文件尚未生成（fresh 观察项）：%s" % CONTRACT_REL],
                    "rows": rows}
        return {"ok": False, "errs": errs + load_err, "warns": warns, "rows": rows}

    # ① 角色声明
    if d.get("role") != "config":
        errs.append("契约 role 须为 config（人写规格、禁程序写），实为 %r" % d.get("role"))
    if not (d.get("source") or {}).get("manual_by"):
        errs.append("契约缺 source.manual_by（人写规格须有出处）")
    for key in ("_why", "_law"):
        if not d.get(key):
            errs.append("契约缺 %s（无为什么/无纪律＝装饰）" % key)

    # ② E1–E5 每条有定义+载体
    ess = d.get("essence") or {}
    for e in E_KEYS:
        rec = ess.get(e) or {}
        miss = [f for f in REQUIRED_E_FIELDS if not rec.get(f)]
        if miss:
            errs.append("%s 缺字段：%s" % (e, ",".join(miss)))
        carrier_ok = _resolve_carrier(root, rec.get("criterion", ""))
        if carrier_ok is False:
            errs.append("%s 消费载体不可解析：%s" % (e, rec.get("criterion", "")[:80]))
        elif carrier_ok is None:
            warns.append("%s 未给出可解析的路径型载体（须人工确认消费边）" % e)
        _pass = not miss and carrier_ok
        rows.append({"item": "ESS", "level": "体检位",
                     "doc": "通过" if _pass else "有缺口",
                     "guard": "EXIT=0（已满足）" if _pass else "EXIT=1（缺定义/载体不可解析）",
                     "note": "%s %s｜机检=%s｜载体=%s" % (
                         e, rec.get("name", "?"), rec.get("machine_checkable", "?"),
                         "可解析" if carrier_ok else ("未定位" if carrier_ok is None else "不可解析"))})

    # ③ 8 月吸收项
    extras = (d.get("a2_extras_from_august") or {}).get("items") or []
    if len(extras) < 1:
        errs.append("缺 8 月吸收项：契约须显式承接 A2 提炼的机制")
    for it in extras:
        miss = [f for f in REQUIRED_EXTRA_FIELDS if not it.get(f)]
        if miss:
            errs.append("吸收项 %s 缺字段：%s" % (it.get("id", "?"), ",".join(miss)))
        ok = _resolve_carrier(root, it.get("existing_carrier", ""))
        if ok is False:
            errs.append("吸收项 %s 载体不可解析" % it.get("id", "?"))
        _pass = not miss and ok
        rows.append({"item": "ESS-A2", "level": "体检位",
                     "doc": "通过" if _pass else "有缺口",
                     "guard": "EXIT=0（已满足）" if _pass else "EXIT=1（吸收项缺载体/字段）",
                     "note": "%s %s" % (it.get("id", "?"), it.get("status", "?"))})

    # ④ 接口声明三层
    idecl = d.get("interface_declaration") or {}
    layers = idecl.get("definition_layers") or []
    if len(layers) < 3:
        errs.append("interface_declaration.definition_layers 须有 essence/form/content 三层")
    if not idecl.get("answer"):
        errs.append("interface_declaration 缺 answer（身份定义未显式声明）")
    for lay in layers:
        ok = _resolve_carrier(root, lay.get("carrier", ""))
        if ok is False:
            errs.append("接口层 %s 的 carrier 不可解析" % lay.get("layer", "?"))
    _if_pass = len(layers) >= 3 and bool(idecl.get("answer"))
    rows.append({"item": "ESS-IF", "level": "体检位",
                 "doc": "通过" if _if_pass else "有缺口",
                 "guard": "EXIT=0（已满足）" if _if_pass else "EXIT=1（身份未分层声明/载体不可解析）",
                 "note": "宿主编译单元=skill 目录（装载接口）；认知本体=E1–E5（本契约）"})

    return {"ok": not errs, "errs": errs, "warns": warns, "rows": rows,
            "counts": {"essence": len(ess), "extras": len(extras), "layers": len(layers)}}


def _selftest():
    import tempfile
    checks = []

    def ck(cond, msg):
        checks.append((bool(cond), msg))

    a = audit(ROOT)
    ck(a["ok"], "现行契约体检应 PASS（errs=%s）" % a["errs"][:2])
    ck(a["counts"]["essence"] == 5, "应恰有 E1–E5 五条")

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / CONTRACT_REL
        p.parent.mkdir(parents=True, exist_ok=True)
        base = json.loads((ROOT / CONTRACT_REL).read_text(encoding="utf-8"))
        # 负例 1：删 E3
        bad = json.loads(json.dumps(base))
        del bad["essence"]["E3"]
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        ck(not audit(td)["ok"], "删 E3 应判红")
        # 负例 1b（输出一致性）：通过行须 EXIT=0，E3 缺口行须 EXIT=1——
        # 修复前 guard 是硬编码常量，所有行恒显示 EXIT=1（含"通过"行），
        # 判据虽对、展示自相矛盾。此断言证明 guard 从判定状态派生而非恒真。
        _r = audit(td)["rows"]
        _e3 = [x for x in _r if x["item"] == "ESS" and "E3" in x["note"]]
        ck(bool(_e3) and _e3[0]["doc"] == "有缺口" and _e3[0]["guard"].startswith("EXIT=1"),
           "缺口的 E3 行须标'有缺口'+EXIT=1")
        ck(all(x["guard"].startswith("EXIT=0") for x in _r if x["doc"] == "通过"),
           "所有'通过'行 guard 须 EXIT=0（不得恒挂 EXIT=1）")
        # 负例 2：载体改成不存在的文件
        bad = json.loads(json.dumps(base))
        bad["essence"]["E1"]["criterion"] = "no_such_guard_xyz.py"
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        ck(not audit(td)["ok"], "载体不可解析应判红")
        # 负例 3：role 改成 authoritative
        bad = json.loads(json.dumps(base))
        bad["role"] = "authoritative"
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        ck(not audit(td)["ok"], "role 非 config 应判红")
        # 负例 4：删接口声明 answer
        bad = json.loads(json.dumps(base))
        bad["interface_declaration"]["answer"] = ""
        p.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        ck(not audit(td)["ok"], "身份未声明应判红")
        # 负例 5：契约缺失
        p.unlink()
        ck(not audit(td)["ok"], "契约缺失应判红")

    bad_n = sum(1 for ok, _ in checks if not ok)
    print("essence_contract selftest: %d checks, %d failed" % (len(checks), bad_n))
    for ok, msg in checks:
        if not ok:
            print("  FAIL:", msg)
    return 0 if bad_n == 0 else 1


def main():
    ap = argparse.ArgumentParser(description="底座契约 E1–E5 结构体检")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args()
    if a.selftest:
        return _selftest()
    r = audit(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("底座契约 E1–E5：%s" % ("PASS" if r["ok"] else "FAIL"))
        for e in r["errs"]:
            print("  ERR ", e)
        for w in r["warns"]:
            print("  WARN", w)
        for row in r["rows"]:
            print("  [%s] %s %s — %s" % (row["item"], row["doc"], row["note"][:60], row["guard"]))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
