#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""负例回归集（R153）：把"手工双向自证"变成可复跑的机器样本。

**为什么这是最贵的一件事**：此前每轮修完判据，我都手工做一次"注入缺陷→确认判红→复位"。
这个动作的价值极高（它证明修复不是放宽阈值换来的 PASS），但它**完全依赖我在场**：
换人不会做，我也可能忘。按在场性三问——无声明载体、无元门禁、换人结果不同 ——
它是典型的在场依赖。本模块把它变成资产：

  每个样本 = (判据, 注入, 期望)
  跑法     = 复制树到临时目录 → 注入 → 跑 gate → 断言 → 丢弃（不污染工作区）

由此一次拿到三件事：
  ① **L3 收敛层的单调性**：已修缺陷永不回退（样本必须持续判红）。这是"不回退"的载体，
     此前 L3 零条判据。收敛层要的"单调"不是抽象概念，就是"回归集不缩水"。
  ② **螺旋环的载体**：新增判据必须在**历史缺陷样本**上判红才算闭环。
     JR 三问里"⑥ 用新结论复查③旧缺陷"从此有机器形态，不再靠自觉。
  ③ **fail-closed 的样本形态**：注入"证据缺失"，断言**不产生通过**。
     "不造假达标"要说的话是"永不把未达标报成达标"，它的可判定形式就是这条。

幂等（L3 的另一半）：同一输入跑两遍，裁定必须逐字相同。
一个不幂等的判据系统，任何"修复"都无法被确认有效——因为第二次跑出来的结论不可比。

用法：
  python specimens.py --run          # 跑全部样本
  python specimens.py --list         # 列样本
  python specimens.py --add          # 由当前实测自动补登（只增不删）
退出码：0 全过；1 有样本未达预期（= 收敛层破，须先修再谈其它）。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
from pathlib import Path  # R166：register() 用 Path；缺 import 会 NameError
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
REG = os.path.join("archive", ".specimens.json")
STATE = os.path.join("archive", ".specimens-state.json")
# R215：复制射程按"判据实际读什么"收口。dist/（含 26 MB node_modules）是**发布物**，
# 不是判据输入；PORT/PKA 在样本树里已用 COGNITION_PORT_SELFTEST_RUNNING 跳过并有独立自证。
# 之前每样本复制 83 MB（26 样本≈2 GB），使环境耗时被误当成判据慢/卡；这不是等待问题，
# 是复制对象射程过宽。样本注入清单实测零处指向 dist/node_modules，跳过不改变断言面。
SKIP = {"__pycache__", ".git", ".specimens-tmp", "dist", "node_modules", "_build"}

# R167 时间判据：样本预算 = max(下限, 比例×冷跑基线)。下限是"人可等待"的物理量，
# 比例是"环境可缩放"的物理量；两者缺一：只写绝对值→换台机器就红（本轮实测）；
# 只写比例→基线被一次噪声拉高，预算跟着放水。上限只管基线测量本身别无限等。
BASE_CEIL = 1800.0
BUDGET_FLOOR = 180.0
BUDGET_RATIO = 4.0


def load_reg(root):
    p = os.path.join(root, REG)
    if not os.path.exists(p):
        return {"version": 3, "note": "", "specimens": []}
    return json.loads(io.open(p, encoding="utf-8").read())


def save_reg(root, reg):
    json.dump(reg, io.open(os.path.join(root, REG), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


# R168：注入原语的取值域**不再手抄**，由执行器的分派表派生（见 apply_mutation）。
# 原值是 ("write","delete","replace","append","chmod")：其中 replace/append/chmod
# 执行器根本不认（运行即 ValueError ⇒ 样本报"执行异常"），而执行器真正支持的
# sub / pop_json / set_json / pop_field 又不在域内（登记合法样本反被拒）。
# **同一份清单两个消费者必须同一源**——照抄一份，迟早分叉。
MUTATION_KINDS = ("write", "delete", "sub", "pop_json", "set_json", "pop_field")


def register(root, spec, replace=False):
    """登记一条回归样本（`.specimens.json` 的**唯一写入入口**）。

    为什么必须有入口：这张表此前只能手改，而它是"判据判别力"的唯一定义源。
    手改的代价在 R164 已实测三次——样本通过的依据不是它声称的缺陷（继承了上轮裁定）、
    断言形态在现行规则下不成立（永远不可能命中）、期望靠措辞匹配（命中守则描述串本身）。
    三次都不是"写错了字"，是**没有校验的写入**。故入口必须做四件事：

      ① id 唯一（重复＝两个样本争一个名字，跑起来只有一个的结果被看见）
      ② inject 非空且 kind 在取值域内（否则样本什么都没注入，靠环境状态"命中"）
      ③ expect 至少含一条**结构化**断言（guard/pattern 或 item/doc）；
         只写人类可读描述的样本无法机判，等于没有断言
      ④ 退役样本须带 `retired_why`（可核原因），不许静默删除——
         删了分母会变小，通过率会变好看（用减法达成通过）
    """
    root = Path(root)
    reg = load_reg(str(root))
    sid = (spec.get("id") or "").strip()
    if not sid:
        raise SystemExit("样本缺 id")
    inj = spec.get("inject") or []
    if not inj:
        raise SystemExit("样本 %s 无 inject：没有注入就没有缺陷形态，命中必来自环境" % sid)
    for m in inj:
        k = (m or {}).get("kind")
        if k not in MUTATION_KINDS:
            raise SystemExit("样本 %s 的注入 kind=%r 不在取值域 %s" % (sid, k, MUTATION_KINDS))
    exp = spec.get("expect") or {}
    if not (exp.get("guard") or exp.get("pattern") or exp.get("item") or exp.get("doc")):
        raise SystemExit("样本 %s 的 expect 无结构化断言（guard/pattern/item/doc 至少一项）" % sid)
    if spec.get("retired") and not spec.get("retired_why"):
        raise SystemExit("样本 %s 已退役但缺 retired_why（不可核的退役＝静默删除）" % sid)
    old = [s for s in reg["specimens"] if s.get("id") == sid]
    if old and not replace:
        raise SystemExit("样本 id 已存在：%s（改动用 replace=True，保留 retired 语义）" % sid)
    if old:
        reg["specimens"] = [spec if s.get("id") == sid else s for s in reg["specimens"]]
    else:
        reg["specimens"].append(spec)
    save_reg(str(root), reg)
    return {"id": sid, "replaced": bool(old), "total": len(reg["specimens"])}


def _copy_tree(root):
    """为单样本造一棵独立树。

    R164：**不得继承上一轮的裁定**。原实现整树拷贝，把
    `archive/.specimens-state.json`（上一轮 passed/failed）也带进去了：门禁在样本树里
    读到 `failed` 就追加"回归集失败"ERROR ⇒ **任何样本都自动 exit=1**，
    于是样本"命中"变成必然。实测教训：SP-SC-FAKECOVER / SP-FAILCLOSED 两次"通过"
    都源于此——它们自己抓不到缺陷，只是搭了上一轮失败的便车。

    处理方式是**洗净而非剔除**：文件要留着，因为 `SP-L3-FAILED` 正是往它里面注入
    伪失败来验"门禁读状态"的能力；整份剔掉会把那个样本的前提一起拆掉（实测 Errno 2）。
    只把 `failed` 清空、`passed` 对齐 `total`，让样本树从"上一轮全绿"起步。
    """
    tmp = tempfile.mkdtemp(prefix="spec_")
    dst = os.path.join(tmp, "tree")

    def ignore(d, names):
        return [n for n in names if n in SKIP or n.endswith(".bak") or
                n.startswith(".bak_") or ".bak_sink" in n or
                n == ".specimen-failures"]

    shutil.copytree(root, dst, ignore=ignore)
    _sanitize_state(dst)
    return tmp, dst


def _sanitize_state(dst):
    """把样本树里的回归状态洗成"上一轮全绿"。失败取证目录不洗（它已被 ignore）。"""
    p = os.path.join(dst, "archive", ".specimens-state.json")
    if not os.path.isfile(p):
        return
    try:
        d = json.loads(io.open(p, encoding="utf-8").read())
        d["failed"] = []
        d["passed"] = d.get("total", d.get("passed", 0))
        d["note"] = "样本树：已剥离上一轮裁定（R164），避免失败裁定泄漏成任何样本的 exit=1"
        json.dump(d, io.open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except (ValueError, OSError):
        pass


def _json_ptr(obj, ptr, create=False):
    """指针寻址。`ptr` 可为点分字符串，**也可为字符串列表**（R168）。

    为什么必须支持列表：点分格式表达不了**本身含分隔符的键**。`.stores.json` 的键就是
    `archive/.rules.json` 这种路径——`stores.archive/.rules.json` 被切成
    ["stores","archive/","rules","json"]，寻址必然 KeyError。
    这不是样本写错，是**指针语言表达不了载体**（尺子语法窄于对象形态），
    与「载体形态多于尺子」同一母题在语法层的形态。
    """
    cur = obj
    if isinstance(ptr, (list, tuple)):
        keys = [str(k) for k in ptr]
    else:
        keys = [k for k in str(ptr).split(".") if k]
    for k in keys[:-1]:
        if k not in cur:
            if not create:
                raise KeyError(k)
            cur[k] = {}
        cur = cur[k]
    return cur, (keys[-1] if keys else None)


def apply_mutation(tree, m):
    """最小注入原语集。每个都必须是**可逆/只作用于副本**的——我们操作的是 temp 树。"""
    kind = m["kind"]
    path = os.path.join(tree, m["file"]) if m.get("file") else None
    if kind == "write":
        os.makedirs(os.path.dirname(path), exist_ok=True)
        io.open(path, "w", encoding="utf-8").write(m["text"])
        return "写入 %s (%dB)" % (m["file"], len(m["text"]))
    if kind == "delete":
        if os.path.exists(path):
            os.remove(path)
        return "删除 %s" % m["file"]
    if kind == "sub":
        src = io.open(path, encoding="utf-8").read()
        new, n = re.subn(m["pattern"], m["repl"], src, count=m.get("count", 0))
        io.open(path, "w", encoding="utf-8").write(new)
        return "替换 %d 处" % n
    if kind in ("pop_json", "set_json", "pop_field"):
        obj = json.loads(io.open(path, encoding="utf-8").read())
        cur, last = _json_ptr(obj, m["ptr"])
        if kind == "pop_json":
            for k in m["keys"]:
                cur.pop(k, None)
            n = len(m["keys"])
        elif kind == "set_json":
            cur[last] = m["value"] if isinstance(cur, dict) else cur
            n = 1
        else:  # pop_field：在列表里按过滤条件删字段
            lst = cur if isinstance(cur, list) else cur.get(last)
            n = 0
            for e in lst:
                if all(e.get(k) == v for k, v in (m.get("filter") or {}).items()):
                    for f in m["fields"]:
                        e.pop(f, None)
                    n += 1
        json.dump(obj, io.open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return "改 JSON %s (%d 处)" % (m["file"], n)
    raise ValueError("未知注入原语：%s" % kind)


def src_hash(root):
    """判据实现的哈希——**委托 verdict.impl_hash**，不再各写一份。

    为什么必须内容寻址：时间戳只能证明"跑过"，不能证明"跑的是现在这版判据"。
    判据改了而回归集没复跑，状态文件会一直是绿的。

    R170：本函数是「什么算判据源」的**第三份**定义（verdict / port_audit / 此处）。
    它漏 `archive/*.json`——而门禁的 CT（判据分类学）、WO（写入点）等判定正是读
    `.criteria-index.json` / `.stores.json`。实测同族后果：port_audit 的缓存键
    同样漏索引，新增判据并登记后重跑，25 s 就返回同一条旧错误（命中陈缓存），
    修完了仍报红。故三处收口为：port 用 `verdict.source_hash`（判定输入全集），
    specimens 用 `verdict.impl_hash`（改了就要重放回归的那部分，不含每轮都长的
    治理账本与冷存，否则回归状态会因"写了一轮台账"永久过期）。
    """
    try:
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import verdict as _vd
        return _vd.impl_hash(root or ENG)
    except Exception:
        # fail-closed：拿不到统一定义时不得退回窄键（那正是缺陷本身），
        # 返回随机值 ⇒ 状态永不新鲜 ⇒ 每次都真跑（慢但不骗人）。
        import uuid
        return "nocache-" + uuid.uuid4().hex


def write_state(root, results):
    st = {"at": __import__("time").strftime("%Y-%m-%dT%H:%M:%S"),
          "src_hash": src_hash(root),
          "total": len(results),
          "passed": sum(1 for r in results if r["ok"]),
          "failed": [r["id"] for r in results if not r["ok"]],
          "ids": [r["id"] for r in results]}
    json.dump(st, io.open(os.path.join(root, STATE), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    return st


def run_gate(tree, timeout=180):
    """跑 gate，返回 (rc, blob, matrix)。

    R157：改用 `--json` 并把 errors/warnings/matrix **拼成同一个可搜面**。
    原因：样本原只匹配 gate 的**人读文本**，判据一改措辞样本就"未命中"
    （SP-LC-ORPHAN 即此因失效）——这正是「措辞即契约」，与 JR 书写惯例、
    G1 存在性同一族。结构化面（item/doc/note）稳定，措辞面不稳定。

    R167：`timeout` 不再是一个凭经验写死的绝对值，而是由 run() 传进来的
    **按基线自校准的预算**（见 timebase）。写死 180 s 的后果已实测：整批跑
    30 min，前 7 条样本全报「样本执行异常」，而同样 7 条单跑/小批全过——
    环境冷（新副本 + 磁盘/杀软扫）被算成了产品缺陷，红得像判据失效，其实
    是预算不足。判据的阈值必须是相对量：能随环境缩放，才能换人复现。
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    # R163：PORT/PKA 各自的被审对象是**发布物本体**，且在样本里会重跑"复制+门禁"
    # （改一个 md 就改源哈希 → 缓存失效 → 每样本多 30–40 s）。它们有独立自证
    # （port_audit --selftest / pack_audit --selftest），不需要进每个样本。
    # 用同一枚切断标记声明，跳过在 matrix 里可见（不是静默跳过）。
    env["COGNITION_PORT_SELFTEST_RUNNING"] = "1"
    p = subprocess.run([sys.executable, os.path.join(tree, "scripts", "cognition_gate.py"),
                        "--json"], cwd=tree, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       timeout=timeout, env=env)
    raw = (p.stdout or "") + (p.stderr or "")
    try:
        d = json.loads(p.stdout or "")
    except ValueError:
        return p.returncode, raw, {}
    blob = "\n".join((d.get("errors") or []) + (d.get("warnings") or []) +
                     ["%s %s %s %s" % (r.get("item"), r.get("doc"), r.get("guard"),
                                       r.get("note")) for r in d.get("matrix") or []])
    matrix = {str(r.get("item")): r for r in d.get("matrix") or []}
    return p.returncode, blob + "\n" + raw, matrix


def _no_gate_evidence(rc, out):
    """门禁是否**没有给出任何可判证据**。

    R215：环境冷启动/杀软扫描可能直接终止子进程（Windows 实测 exit=0x40010004），
    stdout/stderr 全空。它与超时同属"环境未给出证据"，不是"判据抓不到缺陷"。
    但只要有任何输出（含 traceback），就按真实失败处理，不重试——否则会把确定性
    崩溃洗成偶发。重跑放宽的是取证据机会，不是期望断言。
    """
    return not (out or "").strip()


def run_gate_retry(tree, budget):
    """跑一次门禁；**超时或无证据**才热跑一次。返回 (rc, blob, matrix, note)。

    超时是"环境未给出证据"，不是"判据抓不到缺陷"：同一条样本冷跑超时、热跑
    20 s 通过，本轮实测 7/7。R215 补上同族的第二形态：子进程被环境终止且输出全空。
    两者都只重跑一次，并把首次情形写进 why；**重跑后仍无证据照样判红**（fail-closed）。
    放宽的只有取证据机会与等待时间，期望断言一条不动。
    """
    try:
        rc, out, mx = run_gate(tree, timeout=budget)
    except subprocess.TimeoutExpired:
        try:
            rc, out, mx = run_gate(tree, timeout=budget * 2)
            return rc, out, mx, " | 首次超时 %.0f s，热跑通过" % budget
        except subprocess.TimeoutExpired:
            # 两跑皆超：判红且现场落盘；消息尾部写明"预算耗尽"（取尾不取头）。
            raise subprocess.TimeoutExpired(["cognition_gate.py"], int(budget * 3))
    if _no_gate_evidence(rc, out):
        note = " | 首次无门禁证据（exit=%d，空输出），热跑重取" % rc
        try:
            rc2, out2, mx2 = run_gate(tree, timeout=budget * 2)
            return rc2, out2, mx2, note
        except subprocess.TimeoutExpired:
            raise subprocess.TimeoutExpired(["cognition_gate.py"], int(budget * 3))
    return rc, out, mx, ""


def judge(rc, out, expect, matrix=None):
    """期望判定。

    优先用**结构化断言**（`item` + `doc`）：判据措辞可变，matrix 的 item/doc 稳定。
    `pattern` 降级为可选证据（须与结构化断言同时成立，若两者都给）。
    """
    pat = expect.get("pattern")
    hit = bool(re.search(pat, out)) if pat else True
    if expect.get("item") and matrix is not None:
        r = matrix.get(expect["item"]) or {}
        want = expect.get("doc")
        if want:
            hit = (r.get("doc") == want) and hit
        else:
            hit = bool(r) and hit
    if expect.get("guard") in ("ERROR", "FAIL"):
        ok = hit and rc != 0
    elif expect.get("guard") == "WARN":
        ok = hit
    else:
        ok = hit and rc == 0
    return ok, ("命中" if hit else "未命中") + " / exit=%d" % rc


def dump_failure(sid, payload):
    """失败现场落盘（只写失败，成功不留痕；目录可重建）。"""
    import time as _t
    d = os.path.join(ENG, "archive", ".specimen-failures")
    try:
        os.makedirs(d, exist_ok=True)
        fn = "%s-%s.json" % (sid, _t.strftime("%H%M%S"))
        json.dump(payload, io.open(os.path.join(d, fn), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    except OSError:
        pass          # 取证失败不得改变裁定（裁定已由 judge 作出）


def run(root, only=None):
    reg = load_reg(root)
    results = []
    # --- 幂等：同一输入跑两遍，裁定须逐字相同（L3 另一半） ---
    # R167：这第一跑同时充当**时间基线**。冷跑成本随环境变化（新副本 13 MB、
    # 磁盘/杀软首扫、并发 I/O），样本预算按它缩放；并把基线写进结果，供人核。
    tmp0, t0 = _copy_tree(root)
    try:
        _t = time.time()
        rc1, o1, _ = run_gate(t0, timeout=BASE_CEIL)
        base = max(1.0, time.time() - _t)
        budget = max(BUDGET_FLOOR, BUDGET_RATIO * base)
        rc2, o2, _ = run_gate(t0, timeout=budget * 2)
        idem = (rc1 == rc2 and o1 == o2)
        results.append({"id": "IDEMPOTENT", "criterion": "*", "ok": idem,
                        "why": "两次裁定逐字相同" if idem else
                               "两次裁定不同（exit %d/%d）—— 修复效果不可被确认" % (rc1, rc2)})
        results.append({"id": "TIMEBASE", "criterion": "*", "ok": True,
                        "why": "冷跑基线 %.1f s；样本预算 %.0f s（≥%.0f s，%.1f×基线）"
                               % (base, budget, BUDGET_FLOOR, BUDGET_RATIO)})
    finally:
        shutil.rmtree(tmp0, ignore_errors=True)

    retired = 0
    for sp in reg.get("specimens", []):
        if only and sp["id"] not in only:
            continue
        # R162：退役样本不计入"通过"也不计入"失败"，但**计数可见**（退役≠删除，
        # 分母要留着）。退役前提是「样本的前提物理不成立」，须写明可核原因。
        # 首个退役：SP-L2-DUAL——其判据 `cogledger` 的 L2 输入是
        # `~/.workbuddy/skills/bid-tech-proposal/references/escalation-ledger.json`，
        # 即**另一台文件系统上的另一个 skill**，与 root 无关；副本树里注入任何文件
        # 都不可能被读到，样本永不可能命中。这不是"判据抓不到缺陷"，是判据的
        # 输入不在被审计的树内（宿主耦合），须先解耦才谈得上回归。
        if sp.get("retired"):
            retired += 1
            continue
        tmp, tree = _copy_tree(root)
        try:
            notes = []
            for m in sp["inject"]:
                m2 = dict(m)
                notes.append(apply_mutation(tree, m2))
            rc, out, matrix, tnote = run_gate_retry(tree, budget)
            ok, why = judge(rc, out, sp["expect"], matrix)
            results.append({"id": sp["id"], "criterion": sp.get("criterion"),
                            "from": sp.get("from"), "ok": ok,
                            "why": why + tnote + " | " + "；".join(notes)})
            if not ok:
                # R164：失败现场必须落盘。此前执行器只留一行 why，于是"全量里偶发失败、
                # 单跑复现不了"这一类问题只能靠猜（本轮实测 4 次全量中 1–2 次出现，
                # SP-SC-FAKECOVER / SP-FAILCLOSED 报 `命中 / exit=0`——期望项被报出来了
                # 却没升级为 ERROR）。没有现场，就没有复现，也就没有修复。
                dump_failure(sp["id"], {"rc": rc, "expect": sp.get("expect"),
                                        "why": why, "notes": notes,
                                        "matrix": matrix, "blob": out[-6000:]})
        except Exception as e:
            # R167：异常报告的**截断方向**错过判决依据。`str(TimeoutExpired)` 以
            # `Command '[...python.exe...'` 开头、真正原因（timed out after 180 s）
            # 在末尾；`[:90]` 恒定把原因裁掉，7 条失败只剩同一句"样本执行异常"，
            # 判不了是超时、崩溃还是返回码不可断言。规则：**取尾不取头**（前缀恒同，
            # 尾部才承载差异），且异常路径同样落现场（否则无复现，无从修复）。
            _sm = " ".join(str(e).split())
            results.append({"id": sp["id"], "criterion": sp.get("criterion"), "ok": False,
                            "why": "样本执行异常 %s：%s"
                                   % (type(e).__name__,
                                      _sm if len(_sm) <= 200 else "…" + _sm[-200:])})
            try:
                import traceback as _tb
                dump_failure(sp["id"], {"exc": type(e).__name__, "msg": str(e),
                                        "traceback": _tb.format_exc()[-4000:],
                                        "inject": [dict(m) for m in sp["inject"]],
                                        "notes": notes})
            except Exception:
                pass      # 取证失败不得改变裁定（此处裁定已定：异常即失败）
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--register", default=None,
                    help="登记一条样本（JSON 文件路径；写入 .specimens.json 的唯一入口）")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    reg = load_reg(a.root)
    if a.register:
        spec = json.loads(io.open(a.register, encoding="utf-8").read())
        r = register(a.root, spec, replace=a.replace)
        print("登记 %s（%s）；样本总数 %d" %
              (r["id"], "替换" if r["replaced"] else "新增", r["total"]))
        return 0
    if a.list:
        print("负例回归集：%d 个样本" % len(reg.get("specimens", [])))
        for sp in reg["specimens"]:
            print("  %-18s %-28s 期望 %s  ← %s"
                  % (sp["id"], sp.get("criterion"), sp["expect"].get("guard"),
                     sp.get("from", "")))
        return 0
    res = run(a.root, a.only)
    if not a.only:
        write_state(a.root, res)          # 状态落盘：门禁据此判"齐备 + 新鲜"
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        bad = [r for r in res if not r["ok"]]
        print("负例回归（L3 收敛层）：%d 项，通过 %d，失败 %d"
              % (len(res), len(res) - len(bad), len(bad)))
        for r in res:
            print("  %s %-18s %s" % ("✓" if r["ok"] else "✗", r["id"], r["why"][:100]))
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
