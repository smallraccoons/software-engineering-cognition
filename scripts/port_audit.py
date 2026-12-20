#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""port_audit · 可移植性判据（PORT，R163）。

## 缺陷（实测起点）

把整份插件 `cp -r` 到 `/tmp/port_probe2/cog`，再把 `HOME`/`USERPROFILE` 指向空目录
（模拟"别人的机器"），跑 self 模式门禁：

    结果：FAIL（46 项缺口）
      - LF 落位不可解析 H-0172：…（×45）
      - 认知台账：7 条落位不可解析

**同一份代码，在原位 PASS、在别处 FAIL。** 原位的 PASS 有一部分是假的：
它靠 `~/.workbuddy/skills/bid-tech-proposal` 真的存在、靠 `Path.home()` 兜底。

## 第一性

"可移植"不是形容词，是四个可判定的问：

  P1 位置无关  不依赖自身安装的绝对位置（含不依赖目录名——目录名会被改）
  P2 宿主无关  外部 peer 经探测，缺则降级为「不适用」而非缺陷
  P3 无史可跑  状态为空时能跑，报「首次接入」而非伪缺陷
  P4 能力完整  复制后判据数不降、判定力不降（不是"删掉难搬的部分"）

P4 是防止"用减法达成可移植"——把判据删光当然处处能跑。故 PORT 必须同时报
「范本判据数」与「隔离副本判据数」，两者不等即缺陷。

## 为什么必须子进程跑真门禁

直接调 `check_*()` 会跳过**分派层**：而"没跑"与"跑了通过"在返回值上是同一个东西。
R162 的 TA 自证已在这一点上踩过（直接调 audit() 测不出未初始化阻断）。
本判据同理：只有真门禁进程才知道 exit code 与错误集。

## 缓存键必须含源内容哈希

动态段要 copytree + 跑一次门禁（约 10 s）。缓存键取 `scripts/*.py + references/*.md`
的内容哈希：源不变则复用。**只用文件名+尺寸做键是错的**——改一行同尺寸代码
（删一个字符加一个字符）会命中旧结果，反馈回流失效（用户方法论：派生缓存键
必须含源内容哈希）。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P          # noqa: E402
import peers as _PEERS      # noqa: E402

ENG = _P.ENGINE_ROOT
CACHE_REL = "archive/.port-state.json"
# R163：自指判据必须有终止条件。
# 动态段要跑一次真门禁，而门禁里又会调用本判据 → 不设闸就是无限递归
# （实测：首次接入后门禁 SIGTERM 超时）。用环境标记做深度切断，
# 且**被切断时必须在行里声明**，否则"没跑"会被读成"跑了通过"。
SELF_ENV = "COGNITION_PORT_SELFTEST_RUNNING"

# ── P2/P1 静态面：home 依赖的合法使用点 ───────────────────────
# 只有 peers.py 允许直接触达 home：它是**探测链的最后一环**，且必须回报 how，
# 使"靠 home 兜底"与"靠同级"在输出上可区分。其余任何文件出现 expanduser('~')
# 或 Path.home() 都等于把能力钉在作者机器的布局上。
HOME_ALLOW = {"peers.py"}
HOME_PAT = (
    "expanduser('~')",
    'expanduser("~")',
    "Path.home()",
    "os.environ['HOME']",
    'os.environ["HOME"]',
    "USERPROFILE",
)


def _src_hash():
    """引擎内容哈希——**委托给 verdict.source_hash**，不再各写一份。

    R170：「什么算认知源」是同一物理量，此前有两份定义：
      verdict.source_hash（scripts/*.py + references/*.md + archive 清单 + 治理账本 + 冷存）
      port_audit._src_hash（scripts/*.py + references/*.md + SKILL.md）
    后者漏了 `archive/.criteria-index.json` 等——而**隔离副本门禁的裁定恰恰依赖索引**。
    实测：新增判据并登记后重跑，门禁只花 25 s（对 85 s）就返回同一条旧错误，
    因为缓存键没变 ⇒ 命中陈缓存 ⇒ 修完了仍报红。**缓存键窄于对象＝缓存把修复吃掉。**
    与 R167（derive 缓存键缺源内容哈希）同族，此处按单一源收口：
    两个消费者共用一个定义，谁也不可能单独漂移。
    """
    try:
        import sys as _sys
        here = str(Path(__file__).resolve().parent)
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import verdict as _vd
        return _vd.source_hash(ENG)[0][:16]
    except Exception:
        # fail-closed 的降级方向：拿不到统一定义时**不得**退回窄键（那正是缺陷本身），
        # 返回随机键 ⇒ 缓存永不命中 ⇒ 每次都真跑（慢但不骗人）。
        import uuid
        return "nocache-" + uuid.uuid4().hex[:8]


def scan_home_deps():
    """P1/P2 静态：**按实现**判 home 依赖，不按字面。

    为什么不用文本匹配：首版用 `if "expanduser('~')" in line`，结果把自己的
    docstring、把 `HOME_PAT` 这个列表本身、把 `Path(x).expanduser()`（合法的
    CLI 参数展开）全部抓成本判据的违规——13 条里 12 条是假阳性。
    这与 AD 判据的教训同型：**字符串包含会把"提到"当成"做了"**。

    AST 口径：
      违规  `os.path.expanduser(<常量 ~>)` 赋给模块级名字 —— 把 home 当位移根
      违规  `Path.home()` —— 同上
      合法  无参 `.expanduser()` 方法调用 —— argv 里的 `~` 展开，是 CLI 惯例
      合法  白名单文件（peers.py：探测链最后一环，且回报 how）
    """
    import ast
    d = ENG / "scripts"
    hits, n = [], 0
    if not d.is_dir():
        return hits, 0
    for f in sorted(d.glob("*.py")):
        n += 1
        if f.name in HOME_ALLOW:
            continue
        try:
            src = f.read_text(encoding="utf-8", errors="replace")
            import astindex as _ai
            tree = _ai.get(str(f), errors="replace")
        except Exception:
            continue
        if tree is None:
            continue
        lines = src.split("\n")
        for node in ast.walk(tree):
            bad = None
            if isinstance(node, ast.Call):
                fn = node.func
                nm = getattr(fn, "attr", None) or getattr(fn, "id", None) or ""
                if nm == "expanduser" and isinstance(fn, ast.Attribute) \
                        and isinstance(fn.value, ast.Attribute) \
                        and getattr(fn.value, "attr", "") == "path":
                    # os.path.expanduser(...)：只抓"常量 ~"（无参展开属 CLI 惯例）
                    if node.args and isinstance(node.args[0], ast.Constant) \
                            and str(node.args[0].value).startswith("~"):
                        bad = "os.path.expanduser('~')"
                elif nm == "home" and isinstance(fn, ast.Attribute) \
                        and getattr(fn.value, "id", "") == "Path":
                    bad = "Path.home()"
            if bad:
                ln = getattr(node, "lineno", 0)
                code = lines[ln - 1].strip()[:90] if 0 < ln <= len(lines) else ""
                hits.append({"file": "scripts/" + f.name, "line": ln,
                             "pat": bad, "code": code})
    return hits, n


def _copy_plugin(dst):
    """复制**整份插件**到隔离位置：引擎 + 状态，只剔缓存与备份。

    为什么不剔 state：首版剔掉了 state.json / .sink-ledger.json / .cognition-init.json，
    副本于是成了"未初始化"，门禁报一堆"缺状态快照/无下沉出口"——那是**新项目本来
    就没有**的东西，不是可移植性缺陷。PORT 要测的是 P1「位置无关」：
    同一份东西搬走，判定应当相同。P3「无史可跑」由 bootstrap + uninit 短路另行覆盖，
    不在这里重测（否则两件事混在一个判据里，谁也说不清哪个红了）。
    """
    # R242：`.workbuddy/` 是**本机宿主接线**（hosts.local.json、hooks、mcp 调用记录、
    # tmp），不是插件认知状态。此前它被整目录复制，于是隔离副本仍读着开发者机器的
    # 宿主映射 → 副本里的 DS 检查去验真实安装点，P1 的裁定结果就取决于外部安装态，
    # 而缓存键只含源哈希：DS 补齐后重跑仍报旧红（缓存把修复吃掉，R170 同族）。
    # 声明的隔离（空 home、peer 必须 absent）与实现不符——修法是让副本真的不含它。
    # 该目录不入 `pack.payload()`，故剔除不影响载荷/回执哈希。
    skip_names = {".workbuddy"}
    for item in ENG.iterdir():
        if item.name in skip_names or item.name.startswith(".bak"):
            continue
        if item.is_dir():
            if item.name in (".git",):
                continue
            shutil.copytree(item, dst / item.name,
                            ignore=shutil.ignore_patterns(
                                "__pycache__", "*.pyc", "*.bak", ".bak*",
                                ".rollback"),
                            dirs_exist_ok=True)
        elif item.suffix != ".bak":
            shutil.copy2(item, dst / item.name)


def _run_gate(cwd, home):
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)        # Windows：Path.home() 优先读 USERPROFILE
    env[SELF_ENV] = "1"                   # 切断递归：子进程不再触发 PORT 动态段
    env.pop("COGNITION_WORKSPACE", None)
    env.pop("COGNITION_SKILLS_ROOT", None)
    for k in list(env):
        if k.startswith("COGNITION_PEER_"):
            env.pop(k)
    r = subprocess.run([sys.executable, "scripts/cognition_gate.py", "--json"],
                       cwd=str(cwd), env=env, capture_output=True, timeout=900)
    try:
        d = json.loads(r.stdout.decode("utf-8", "replace"))
    except Exception:
        return {"rc": r.returncode, "errors": ["门禁输出不可解析：%s"
                                               % r.stderr.decode("utf-8", "replace")[-300:]],
                "warnings": [], "rows": []}
    # gate --json 的矩阵键叫 `matrix`（不是 rows）。首版取 rows 恒为空，
    # 于是"射程声明"永远抓不到——**取错键不会报错，只会让检查恒真**。
    return {"rc": r.returncode, "errors": d.get("errors") or [],
            "warnings": d.get("warnings") or [], "rows": d.get("matrix") or []}


def _count_criteria(base_dir):
    """纯读：`<base_dir>/archive/.criteria-index.json` 里的判据条数（-1 = 读不到）。

    入参是**目录**而不是文件路径：路径字面量若留在调用方（dynamic）里，
    WO 判据仍会把"同函数内既有该路径又有写操作"归成写入器，读了也说不清。

    为什么单独成函数：首版把这段内联在 `dynamic()` 里，而 `dynamic()` 又写缓存文件，
    WO 判据按"函数归属"把它算成 `.criteria-index.json` 的**写入器**并判"未申报"。
    归属不精确时，判据只能给出错误的归属——**读与写必须分居两个函数**，
    否则"谁写的"这个问题永远回答不了。
    """
    try:
        d = json.loads((Path(base_dir) / "archive"
                        / ".criteria-index.json").read_text(encoding="utf-8"))
        return len(d.get("criteria") or {})
    except Exception:
        return -1


def _derived_sig():
    """R288：PORT 缓存 key 含派生件新度（SELF_OUTPUTS 排除派生 json 后重扫不触发）。

    R322 母规则修复（缓存键自指循环）：原实现把 archive 下**所有** json 纳入 key，
    但 gate 每轮末尾都写 `.gate-verdict.json`、PORT 自己写 `.port-state.json`——
    这俩是门禁自产收据（verdict.SELF_OUTPUTS）。于是「gate 跑完 → 自产文件 mtime 变
    → dsig 变 → 缓存失效 → 下次 gate 又跑 10 个隔离副本子进程（实测 32s）」，
    形成自指：门禁自己的运行痕迹让缓存永不命中。与 R320 recurrence hash 排除 verdict
    是**同一母规则的第 2 次复发**——自产收据不得进消费它的缓存键。

    修复：以 verdict.GATE_RUN_RECEIPTS 为权威名单排除 gate 运行期自写收据（单一真相源，
    不硬编码）；其余派生产物 mtime 保留（R288 初衷——重扫派生仍触发，实测双向对账）。
    """
    import hashlib as _h
    try:
        import verdict as _vd
        self_outputs = set(_vd.GATE_RUN_RECEIPTS)   # R322：精确子集，不误伤 R288 重扫感知
    except Exception:
        self_outputs = {".gate-verdict.json", ".port-state.json"}  # fail-soft 最小集
    h = _h.sha256()
    try:
        base = Path(str(ENG)) / "archive"
        for p in sorted(base.rglob("*.json")):
            if "__pycache__" in str(p) or ".bak" in p.name:
                continue
            if p.name in self_outputs:   # R322：自产收据不入消费它的缓存键
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            h.update(str(p.relative_to(base)).encode("utf-8"))
            h.update(b"\0" + str(st.st_size).encode() + b"\0" + str(st.st_mtime_ns).encode() + b"\n")
    except Exception:
        pass
    return h.hexdigest()[:16]


def dynamic(force=False):
    """P1–P4 动态：隔离副本 + 空 home 跑真门禁。带内容哈希缓存。"""
    key = _src_hash()
    dsig = _derived_sig()
    cache_p = ENG / CACHE_REL
    if not force:
        try:
            c = json.loads(cache_p.read_text(encoding="utf-8"))
            if c.get("src_hash") == key and c.get("derived_sig") == dsig:
                c["cached"] = True
                return c
        except Exception:
            pass
    tmp = Path(tempfile.mkdtemp(prefix="cog_port_"))
    try:
        dst = tmp / "cog"
        dst.mkdir()
        home = tmp / "fakehome"
        home.mkdir()
        _copy_plugin(dst)
        n_self = _count_criteria(ENG)
        n_copy = _count_criteria(dst)
        res = _run_gate(dst, home)
        # 副本里的 peer 三态（必须 absent：真隔离的证明）
        out = {"src_hash": key, "derived_sig": dsig, "cached": False,
               "rc": res["rc"], "n_errors": len(res["errors"]),
               "errors": res["errors"][:8], "warnings": len(res["warnings"]),
               "n_criteria_self": n_self, "n_criteria_copy": n_copy,
               "state_declared": _declared_na(res["rows"])}
        cache_p.parent.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                           encoding="utf-8")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _declared_na(rows):
    """从门禁 rows 里取"不适用/射程"声明——PASS 必须带射程，否则不可解释。"""
    out = {}
    for r in rows:
        note = str(r.get("note") or "")
        if "不适用" in note or "N/A" in note:
            out[str(r.get("item"))] = note[:160]
    return out


def check_port(root=None, force=False):
    """PORT 判据本体。返回 (errors, rows, warns)。"""
    errors, warns, rows = [], [], []
    hits, n_scan = scan_home_deps()
    if hits:
        for h in hits[:6]:
            errors.append("PORT P1/P2 未经探测的 home 依赖：%s:%d（%s）"
                          % (h["file"], h["line"], h["pat"]))
        if len(hits) > 6:
            errors.append("PORT 另有 %d 处 home 依赖未列出" % (len(hits) - 6))
    if os.environ.get(SELF_ENV):
        # 递归切断：本进程本身是"被 PORT 派出去跑的那次门禁"，不再派下一层。
        # 静态段（便宜、无副作用）照跑，动态段声明跳过——**不冒充已通过**。
        rows.append({"item": "PORT", "level": "体检位",
                     "doc": "通过" if not errors else "未通过",
                     "guard": "未探测的 home 依赖 / 隔离副本未通过 / 判据数不等 → EXIT=1",
                     "note": "扫 %d 脚本｜home 依赖 %d｜动态段跳过（递归切断，%s=1）"
                             % (n_scan, len(hits), SELF_ENV)})
        return errors, rows, warns
    d = dynamic(force=force)
    if d["rc"] != 0:
        for e in d["errors"][:5]:
            errors.append("PORT P1 隔离副本门禁未通过：%s" % e)
        if d["n_errors"] > 5:
            errors.append("PORT 隔离副本另有 %d 项缺口" % (d["n_errors"] - 5))
    if d["n_criteria_self"] != d["n_criteria_copy"]:
        errors.append("PORT P4 能力不完整：范本判据 %s 条 / 副本 %s 条"
                      % (d["n_criteria_self"], d["n_criteria_copy"]))
    if not d["state_declared"]:
        warns.append("PORT 射程声明缺失：隔离副本 PASS 但门禁 rows 里没有"
                     "「不适用/NA」声明——PASS 不可解释")
    rows.append({"item": "PORT", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "未探测的 home 依赖 / 隔离副本未通过 / 判据数不等 → EXIT=1",
                 "note": "扫 %d 脚本｜home 依赖 %d｜隔离副本 rc=%d err=%d｜"
                         "判据 %d/%d｜缓存=%s｜射程声明 %s"
                         % (n_scan, len(hits), d["rc"], d["n_errors"],
                            d["n_criteria_copy"], d["n_criteria_self"],
                            "命中" if d["cached"] else "重算",
                            list(d["state_declared"].keys())[:3] or "无")})
    return errors, rows, warns


def selftest():
    """判别力自证：静态面必须能抓出自己造的一处 home 依赖。"""
    bad = 0
    probe = ENG / "scripts" / "_zz_port_probe.py"
    try:
        probe.write_text("import os\nX = os.path.expanduser('~')\n", encoding="utf-8")
        hits, _n = scan_home_deps()
        got = [h for h in hits if h["file"].endswith("_zz_port_probe.py")]
        if len(got) == 1:
            print("  %-22s → 抓出 OK" % "自造 home 依赖")
        else:
            print("  %-22s → FAIL（命中 %d，应为 1）" % ("自造 home 依赖", len(got)))
            bad += 1
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    hits2, _n = scan_home_deps()
    left = [h for h in hits2 if "_zz_port_probe" in h["file"]]
    if not left:
        print("  %-22s → 清理 OK" % "探针已删")
    else:
        print("  %-22s → FAIL（残留 %d）" % ("探针已删", len(left)))
        bad += 1
    # 反例：peers.py 自身必须**不被**判为违规（它是唯一的合法 home 使用点）
    in_peers = [h for h in hits2 if h["file"].endswith("peers.py")]
    if not in_peers:
        print("  %-22s → 白名单 OK" % "peers.py 不误报")
    else:
        print("  %-22s → FAIL（误报 %d）" % ("peers.py 不误报", len(in_peers)))
        bad += 1
    print("结论：%s 可移植性判据有判别力" % ("PASS" if bad == 0 else "FAIL %d 项" % bad))
    return bad


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="可移植性判据（PORT）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--force", action="store_true", help="忽略缓存重算动态段")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    e, r, w = check_port(a.root, force=a.force)
    if a.json:
        Path(a.json).write_text(json.dumps({"errors": e, "rows": r, "warnings": w},
                                           ensure_ascii=False, indent=1), encoding="utf-8")
    for row in r:
        print("%-6s %s" % (row["item"], row["note"]))
    for x in e:
        print("  ERROR", x)
    for x in w:
        print("  WARN", x)
    print("结论：%s" % ("PASS" if not e else "FAIL %d 项" % len(e)))
    raise SystemExit(0 if not e else 1)


# R163：别名只为不动既有调用点；别名不是第二身份（同一函数对象）。
# R162 的教训：登记名与实现名不一致，CT 按 `def check_*` 抽函数会抽不到，
# 判"索引已失效"。故实现名必须是 `check_*`，且与登记名一致。
audit = check_port
