#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TA · target 模式审计分派（R162）。

## 缺陷的物理量

R162 实测：`bootstrap` 一个只含 `src/app.py` / `tests/` / `README.md` 的项目，
`cognition_gate.py --target <它>` 输出 **39 项缺口，无一项涉及 src/app.py**：

    12 项 = 判据自己的登记表不存在（.criteria-index / .gate-spec / .landing-map …）
    25 项 = 认知台账没写成本仓历史的样子（缺 R1 条目 / 缺五类定义 / 无 JR 记录）
     2 项 = spec 缺失派生的断言

这不是「目标项目有 39 个缺陷」，是**判据根本没有作用于目标项目**。两个独立成因：

① 作用域：判据的输入（登记表/规格/样本）是 **ENGINE 资产**，却从 target 根取。
   一个只有 app.py 的项目当然没有本插件的判据索引——问它要就是问错人。
② 三态：台账类判据把「本仓的历史形态」当成「普适合规」。要求陌生人复现
   作者的 R1 条目、R3–R9 六个 MANUAL 标记、JR 记录——那是**考古**，不是判据。

## 第一性原理下的正解

判据必须回答「我审的是谁」，而不是默认「审我所在的这个目录」。
故：**未声明作用域 = 不适用于被审计项目**（保守），而非「未声明 = 全跑」（现状）。

这正是故障的方向问题：fail-closed 的正确含义是「判据不声明就不得对陌生对象下结论」，
不是「不声明就更严格地判」——后者把不确定变成了 39 条伪缺陷，读者学会忽略输出，
与「全绿 + 假达标」同质。

## 为什么空集必须判红

若某天有人删光了 target 判据，`--target` 会「0 error → PASS」。一个什么都不判的
审计器说我通过，是本插件最不能犯的错。故 **适用判据为 0 → error**，且 PASS 结论
必须带射程声明（判了几条、没判几条）。

## 判据契约

target 判据的登记在 `archive/.criteria-index.json` 的 `criteria[name].applies_to`
（列表，含 "target" 才算）。实现函数在本模块内，名字与判据名一致，签名
`f(target_root) -> (errors, rows, warns)`。登记走 `registry.add_criterion`（唯一入口），
不手改 json。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P  # noqa: E402

# 产物目录名：出现即说明「有交付物」，但声明若未覆盖它，交付就不可审计。
_PRODUCT_DIRS = ("dist", "build", "out", "output", "release", "deliverables", "输出")
_TEXT_SUFFIX_HINT = 4096  # 仅用于报告「空壳」时不误判 0 字节占位


def _read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ── 声明载体解析：只认「显式声明」的产物清单，不猜意图 ──────────────────
def read_declarations(root: Path):
    """返回 (items, carriers, notes)。

    items: [(relpath, source)] —— source 说明这条声明出自哪个载体，供回显可核。
    carriers: 找到的载体文件名列表（空 = 不可审计）。
    """
    items, carriers, notes = [], [], []

    # ① deliverables.json / artifacts.json：最权威，显式清单
    for name in ("deliverables.json", "artifacts.json"):
        d = _read_json(root / name)
        if d is None:
            continue
        carriers.append(name)
        seq = d.get("items") if isinstance(d, dict) else d
        if not isinstance(seq, list):
            notes.append("%s：顶层既非清单也无 items 列表，跳过" % name)
            continue
        for it in seq:
            if isinstance(it, str):
                items.append((it, name))
            elif isinstance(it, dict):
                p = it.get("path") or it.get("file") or it.get("name")
                if p:
                    items.append((str(p), name))

    # ② package.json：main / bin / files（npm 的产物声明）
    pkg = _read_json(root / "package.json")
    if isinstance(pkg, dict):
        carriers.append("package.json")
        if isinstance(pkg.get("main"), str):
            items.append((pkg["main"], "package.json:main"))
        bins = pkg.get("bin")
        if isinstance(bins, str):
            items.append((bins, "package.json:bin"))
        elif isinstance(bins, dict):
            for k, v in bins.items():
                if isinstance(v, str):
                    items.append((v, "package.json:bin.%s" % k))
        for f in (pkg.get("files") or []):
            if isinstance(f, str) and not f.endswith("/"):
                items.append((f, "package.json:files"))

    # ③ MANIFEST.in：include / recursive-include（有则说明「声明了交付集合」）
    mf = root / "MANIFEST.in"
    if mf.is_file():
        carriers.append("MANIFEST.in")
        try:
            for line in mf.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if parts[0] in ("include",) and len(parts) > 1:
                    items.append((parts[1], "MANIFEST.in:include"))
                elif parts[0] in ("recursive-include",) and len(parts) > 1:
                    items.append((parts[1], "MANIFEST.in:recursive-include"))
        except OSError as exc:
            notes.append("MANIFEST.in 不可读：%s" % exc)

    # 去重但保留出处（同路径两处声明只报一次，出处合并）
    seen, uniq = {}, []
    for rel, src in items:
        rel = rel.strip().replace("\\", "/").lstrip("./")
        if not rel:
            continue
        if rel in seen:
            seen[rel] = seen[rel] + "," + src
            continue
        seen[rel] = src
        uniq.append(rel)
    return [(r, seen[r]) for r in uniq], carriers, notes


def check_target_contract(root):
    """TM · 交付契约双向对账。返回 (errors, rows, warns)。"""
    root = Path(root)
    errors, warns = [], []
    items, carriers, notes = read_declarations(root)

    missing, empty, ok = [], [], 0
    for rel, src in items:
        p = root / rel
        if not p.exists():
            missing.append((rel, src))
        elif p.is_file() and p.stat().st_size == 0:
            empty.append((rel, src))
        else:
            ok += 1

    # 声明 → 存在（这一向抓的是「声明了但没交付」＝伪造交付）
    for rel, src in missing:
        errors.append("TM 声明失效：%s 声明了 %s，但该路径不存在（出处 %s）"
                      % (src.split(":")[0], rel, src))
    # 存在但 0 字节：路径对了、内容是空壳，交付物的最低要求是非空
    for rel, src in empty:
        errors.append("TM 空壳交付：%s 存在但 0 字节（出处 %s）——路径合规不等于交付"
                      % (rel, src))

    # 存在 → 声明（这一向抓的是「有产物但没人认领」，反向漏报）
    undeclared = []
    for dname in _PRODUCT_DIRS:
        d = root / dname
        if not d.is_dir():
            continue
        if any(rel.split("/")[0] == dname for rel, _ in items):
            continue
        n = sum(1 for _ in d.rglob("*") if _.is_file())
        if n:
            undeclared.append((dname, n))
    for dname, n in undeclared:
        warns.append("TM 未声明产物：%s/ 下有 %d 个文件，但无任何声明载体覆盖它"
                     "——有产物无声明＝无法对账（不是缺陷，是分母缺失）" % (dname, n))

    if not carriers:
        warns.append("TM 无可审计载体：未找到 deliverables.json / package.json / MANIFEST.in"
                     "——本判据分母为 0，结论不代表交付物完整；补任一载体后方可对账")
    for n in notes:
        warns.append("TM 解析提示：%s" % n)

    row = {
        "item": "TM",
        "level": "MACHINE",
        "doc": "通过" if not errors else "有缺口",
        "guard": "是（声明→存在、存在→声明 双向）",
        "note": "载体 %d 个%s｜声明项 %d（合规 %d / 缺失 %d / 空壳 %d）｜未声明产物目录 %d"
                % (len(carriers), ("：" + "/".join(carriers)) if carriers else "",
                   len(items), ok, len(missing), len(empty), len(undeclared)),
    }
    return errors, [row], warns


# ── 登记表读取：判据清单从 ENGINE 取（不是从 target 取） ────────────────
IDX_REL = "archive/.criteria-index.json"


def load_index():
    """读**引擎**的判据索引。返回 dict；不可读返回 None（调用方判红）。"""
    return _read_json(_P.eng(IDX_REL))


def declared_for(idx, scope="target"):
    """取出显式声明适用于该作用域的判据名（保序，与索引同序）。"""
    crit = (idx or {}).get("criteria") or {}
    out = []
    for name, spec in crit.items():
        ap = spec.get("applies_to")
        if isinstance(ap, list) and scope in ap:
            out.append(name)
    return out


# R163：登记名与实现函数名必须同一。R162 的实现叫 audit、登记叫 check_target_contract
# ——**两个名字指同一物**，于是 CT 按 `def check_*` 抽函数时抽不到，判它"索引失效"。
# 这不是 CT 的射程问题，是"名字当身份"的又一形态：一个物有两个名字，
# 用哪个名字去查都能对上一半、错一半。现统一为登记名（gate 内判据的命名习惯）。
_IMPL = {"check_target_contract": check_target_contract}


# ── 自证：判据的判据（防回退） ───────────────────────────────────────────
def check_target_selfproof(gate_py=None, python=None, tmp_base=None):
    """R162 自证：target 模式的四件事必须同时成立，缺一即报红。

    「上轮实测通过」不构成保证——判据能被后续改动静默关掉，且门禁仍全绿。
    故把本轮的实测期望值固化成可复跑用例：

      ① 正例不误报：声明项都存在 → 0 error（判据不能把合规判成缺陷）
      ② 负例被抓：声明了不存在的路径 / 0 字节空壳 → 各报 1 条（有判别力）
      ③ 未初始化不阻断：只有 src/app.py 的项目 → 不得 exit 2（前提按需成立）
      ④ 空集判红：不存在「适用 0 条却 PASS」的路径（防空转）
         用 ④' 代替：断言 applicable ≥ 1 且 N/A ≥ 1（两条同时可见，分母不消失）

    用子进程跑真门禁，而不是直接调 audit()：要测的是**分派**（谁被跑、谁被 N/A），
    只调判据函数会把分派层跳过——这正是 R161 之前「判据抓自己抓不到」的原因。
    """
    import os
    import subprocess
    import tempfile

    gate_py = gate_py or str(_P.eng("scripts", "cognition_gate.py"))
    python = python or sys.executable
    base = Path(tmp_base or tempfile.mkdtemp(prefix="cog_selfproof_"))
    errors, rows, warns = [], [], []

    def _mk(name, decl=None, extra=None):
        d = base / name
        (d / "src").mkdir(parents=True, exist_ok=True)
        (d / "src" / "app.py").write_text("x=1\n", encoding="utf-8")
        for rel, body in (extra or {}).items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        if decl is not None:
            (d / "deliverables.json").write_text(
                json.dumps({"items": decl}, ensure_ascii=False), encoding="utf-8")
        return d

    def _run(d):
        pr = subprocess.run([python, gate_py, "--target", str(d), "--json"],
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=120)
        try:
            return pr.returncode, json.loads(pr.stdout or "{}")
        except ValueError:
            return pr.returncode, {}

    # ① 正例
    ok_dir = _mk("ok", [{"path": "src/app.py"}])
    rc, js = _run(ok_dir)
    if rc != 0 or js.get("errors"):
        errors.append("TA 自证失败①：合规项目被判缺陷（rc=%s errors=%s）"
                      % (rc, (js.get("errors") or [])[:2]))
    # ② 负例：缺失 + 空壳
    bad_dir = _mk("bad", [{"path": "src/nope.exe"}, {"path": "empty.bin"}],
                  {"empty.bin": ""})
    rc, js = _run(bad_dir)
    got = " ".join(js.get("errors") or [])
    if rc != 1 or "声明失效" not in got or "空壳" not in got:
        errors.append("TA 自证失败②：缺失/空壳未被同时抓出（rc=%s errors=%s）"
                      % (rc, (js.get("errors") or [])[:2]))
    # ③ 未接入项目不得阻断
    naked = _mk("naked")
    rc, js = _run(naked)
    if rc == 2:
        errors.append("TA 自证失败③：未初始化项目被 fail-closed 阻断（rc=2）"
                      "——审计别人不该要求别人先接入")
    # ④ 分母可见：适用与不适用同时 >0
    ap, na = js.get("criteria_applicable"), js.get("criteria_na")
    if not ap or not na:
        errors.append("TA 自证失败④：分派计数不可见（applies=%s na=%s）"
                      "——分母消失则「0 缺陷」不可解释" % (ap, na))

    row = {"item": "TA", "level": "MACHINE",
           "doc": "通过" if not errors else "有缺口",
           "guard": "是（子进程跑真门禁，四用例）",
           "note": "①正例 0 误报 ②负例双抓 ③未接入不阻断 ④分母可见"
                   if not errors else "；".join(errors)}
    if os.environ.get("COG_SELFPROOF_KEEP"):
        warns.append("TA 自证临时目录保留：%s" % base)
    else:
        import shutil
        shutil.rmtree(base, ignore_errors=True)
    return errors, [row], warns


def run(target_root, names):
    """跑已声明的 target 判据。返回 (errors, rows, warns, missing_impl)。"""
    errors, rows, warns, no_impl = [], [], [], []
    for name in names:
        # R163：登记键有两种合法形态——gate 内用裸名，其它文件用 `file#fn`
        # （R155 定的规矩，为的是同名不同物可区分）。故查实现时按**函数名**取，
        # 而不是按登记键全串取；否则同一判据换个登记文件就被判"申报空气"。
        # 判据抓过我此处：改名为 `target_audit#check_target_contract` 后，
        # TA 自证立刻报"已声明但无实现"——登记形态变更不是缺陷，查法须跟上。
        fn = name.split("#", 1)[1] if "#" in name else name
        f = _IMPL.get(fn)
        if f is None:
            # 声明了却没有实现 = 判据只存在于表上（「申报空气」反向）
            no_impl.append(name)
            continue
        try:
            e, r, w = f(target_root)
        except Exception as exc:            # 判据自身异常不得静默通过
            e, r, w = (["%s 异常：%s" % (name, exc)], [], [])
        errors.extend(e)
        rows.extend(r)
        warns.extend(w)
    for name in no_impl:
        errors.append("target 判据 %s 已声明但无实现——申报了空气，不得计为通过" % name)
    return errors, rows, warns, no_impl


# R163：登记名 = 实现名。别名只为不动既有调用点（gate 侧 `.selfproof()`）；
# 别名不是第二个身份——它指向同一函数对象，改实现只有一处。
selfproof = check_target_selfproof
