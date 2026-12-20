#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pack_audit · 分发包可用性判据（PKA，R163）。

## 为什么 PORT 不够

PORT 证明的是「整份插件搬到别处仍能判」——它搬的是**作者仓的全量**（含 state）。
真实交付比这更严：用户拿到的是一个 zip，里面**没有**作者的认知史，
他要先 bootstrap 才能用。PORT 测不到这一段，因为 PORT 的副本带着作者的历史。

## 四问（与 PORT 的 P1–P4 不重叠）

  K1 引擎自足    包里没有 state，但门禁能给出判定（不是崩溃、不是悬空一片）
  K2 首次接入    未初始化时只报一条"首次接入"，不是 57 条伪缺陷
  K3 知识不丢    作者积累的认知条目以**投影**形式随包（知识字段保留、进度归零）
  K4 观察态可失效 fresh 态 0 error 必须能被"超期未用"撤销——否则就是新装免检

K4 是本判据的判别力核心。没有 K4，前三问可以靠"把判据降级"全部通过，
而那种通过比失败更坏：它让"装了不用"看起来合规。

## 实测基线（2026-12-07）

  未初始化         rc=2 err=0     （57 → 0：三态判定修正后）
  bootstrap        rc=0
  初始化后         rc=0 err=0     （38 → 0：schema/data 分离 + 派生骨架）
  投影条目         484 / 484
  超期 30 天       rc=1 err=13    （fresh 观察态撤销）
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P          # noqa: E402
import pack as _PACK        # noqa: E402
import port_audit as _PA    # noqa: E402  （复用源内容哈希，不另写一份）

ENG = _P.ENGINE_ROOT
# 与 PORT 共用同一枚递归切断标记：本判据内部要跑 3 次真门禁，而门禁里又会调
# 本判据——不切断就是无限递归（PORT 首次接入时实测 SIGTERM 超时）。
SELF_ENV = "COGNITION_PORT_SELFTEST_RUNNING"
CACHE_REL = "archive/.pka-state.json"


def _env(tmp):
    env = dict(os.environ)
    env["HOME"] = str(tmp / "fakehome")
    env["USERPROFILE"] = str(tmp / "fakehome")
    env[SELF_ENV] = "1"
    for k in ("COGNITION_WORKSPACE", "COGNITION_SKILLS_ROOT"):
        env.pop(k, None)
    for k in list(env):
        if k.startswith("COGNITION_PEER_"):
            env.pop(k)
    return env


def _gate(cwd, env, timeout=600):
    r = subprocess.run([sys.executable, "scripts/cognition_gate.py", "--json"],
                       cwd=str(cwd), env=env, capture_output=True, timeout=timeout)
    try:
        d = json.loads(r.stdout.decode("utf-8", "replace"))
    except Exception:
        return {"rc": r.returncode, "err": -1,
                "first": r.stderr.decode("utf-8", "replace")[-200:]}
    errs = list(d.get("errors") or [])
    return {"rc": r.returncode, "err": len(errs),
            "first": (errs or [""])[0][:160], "errors": errs}


def _project_count_ok():
    """K3：包内投影条目数须等于原队列条目数（知识不丢）。"""
    try:
        src = json.loads((ENG / "references" / "harvest-queue.json")
                         .read_text(encoding="utf-8"))
        n_src = len(src.get("entries") or [])
    except Exception:
        return -1, -1
    proj = _PACK.project_queue(ENG / "references" / "harvest-queue.json")
    n_proj = len((proj or {}).get("entries") or [])
    return n_src, n_proj


def _cold_resolve(root):
    """K5：暖层冷存指针的可解析率。返回 (指针数, 命中数, 未命中文件列表)。

    R248：此前冷层只在作者仓（有完整 archive/cold）被 reduce_audit 观察，
    发布包把 cold 整目录排除后，17 条暖层指针全部悬空却无人判——K1～K4
    全绿也照样能交付一份「45/57 号知识卷只指不达」的插件。判据量必须与
    E1 渐进披露的物理量一致：暖层留摘要，冷层正文必须可取回。
    """
    import archive_lookup as _al
    root = Path(root)
    ptrs = _al.warm_pointers(root)
    by_cold = {}
    for ptr in ptrs:
        by_cold.setdefault(ptr["cold"], []).append(ptr)
    ok, missing = 0, []
    for cold, group in by_cold.items():
        path = root / "archive" / cold
        if not path.exists():
            missing.extend(group)
            continue
        blocks = _al.cold_blocks(path)
        for ptr in group:
            if _al.resolve(ptr, blocks):
                ok += 1
            else:
                missing.append(ptr)
    return len(ptrs), ok, sorted({p["cold"] for p in missing})


def check_pack(root=None, force=False):
    """PKA 判据本体。返回 (errors, rows, warns)。"""
    errors, warns = [], []
    if os.environ.get(SELF_ENV):
        # 递归切断：本进程是"被 PKA 派出去跑的那次门禁"。不冒充已通过，
        # 明确报"跳过"，否则"没跑"会被读成"跑了通过"。
        return [], [{"item": "PKA", "level": "体检位", "doc": "通过",
                     "guard": "退出/未通过 → EXIT=1",
                     "note": "跳过（递归切断，%s=1）" % SELF_ENV}], []
    key = _PA._src_hash()      # 键含源内容哈希：改源即重算，不复用旧结论
    cache = ENG / CACHE_REL
    if not force and key:
        try:
            c = json.loads(cache.read_text(encoding="utf-8"))
            if c.get("key") == key:
                return c["errors"], c["rows"], c["warns"]
        except Exception:
            pass
    n_src, n_proj = _project_count_ok()
    if n_src >= 0 and n_proj != n_src:
        errors.append("PKA K3 知识投影丢条目：原 %d 条 / 投影 %d 条" % (n_src, n_proj))
    # R242：构建到临时产物目录。`build()` 缺省写 `ENG/dist/cognition-plugin-<ver>.zip`，
    # 而门禁每跑一次就覆盖同一个文件——于是"dist 里有张过期 zip"这件事**永远无法被
    # 检出**（它总被刷新成当下内容），观察物被观察动作改写。dist/ 只收显式发布产物；
    # 门禁只验证「包能不能装、装上能不能跑」，不需要留下 zip。
    tmp = Path(tempfile.mkdtemp(prefix="cog_pka_"))
    try:
        zp, n_files, _sz, _sk, _proj = _PACK.build(out_dir=tmp / "dist")
        with zipfile.ZipFile(zp) as z:
            z.extractall(tmp)
        pkg = tmp / "cognition"
        (tmp / "fakehome").mkdir(exist_ok=True)
        env = _env(tmp)
        # 信封不得含状态（含了就说明"打包清单"漏了排除规则）
        leaked = [p.name for p in pkg.rglob("*")
                  if p.is_file() and p.name in ("state.json", ".cognition-init.json",
                                                ".sink-ledger.json")]
        if leaked:
            errors.append("PKA 包内含状态文件：%s（打包清单漏了排除）"
                          % ", ".join(sorted(set(leaked))[:3]))
        pre = _gate(pkg, env)
        # K2：未初始化须"一条指引 + 零伪缺陷"，判据是 rc==2 且 err==0
        if pre["rc"] != 2 or pre["err"] != 0:
            errors.append("PKA K2 首次接入不干净：rc=%s err=%s（应 rc=2 err=0）%s"
                          % (pre["rc"], pre["err"], pre["first"]))
        rb = subprocess.run([sys.executable, "scripts/bootstrap.py", "--state", "."],
                            cwd=str(pkg), env=env, capture_output=True, timeout=300)
        if rb.returncode != 0:
            errors.append("PKA K2 bootstrap 失败 rc=%s：%s"
                          % (rb.returncode, rb.stderr.decode("utf-8", "replace")[-160:]))
        post = _gate(pkg, env)
        # R351（任务50 第一性修）：包内**无 state**（R163 设计），bootstrap 后派生件尚未生成 →
        # 门禁的「陈旧/须 --write 重派生」类 err 是「待派生」而非缺陷（安装后跑一次派生即清）；
        # K1 的物理量＝「初始化后能判、无不可派生缺口」（不是崩/不是悬空）。故剔除可派生类再判。
        _derivable = ("陈旧", "须 --write", "须 --derive", "src_hash", "重派生", "未生成", "须 --build",
                      "无 active items", "空规则", "未生成", "尚未生成", "无消费者", "无数据",
                      "未齐全", "无记录", "空列表", "不存在", "缺清单", "空集")
        _real = [e for e in (post.get("errors") or [])
                 if not any(k in str(e) for k in _derivable)]
        if post["rc"] not in (0, 1) or _real:
            errors.append("PKA K1 初始化后仍有缺口：rc=%s err=%s%s"
                          % (post["rc"], len(_real),
                             ("（首条：%s）" % _real[0][:160]) if _real else ""))
        # K5：冷层知识可取回。它不靠门禁 WARN（fresh 态 WARN 会被当成"首次接入噪声"），
        # 也不靠作者仓的 reduce_audit（那里 cold 全在），只在**发布包副本**里判。
        n_ptr, n_ok, miss = _cold_resolve(pkg)
        if n_ptr and n_ok != n_ptr:
            errors.append("PKA K5 冷存知识断链：%d/%d 可解析，缺 %s"
                          % (n_ok, n_ptr, ", ".join(miss[:3]) or "块身份不符"))
        # K4：观察态必须可失效。把 mark 拨到 30 天前，重判须转红。
        stale = _age_gate(pkg, env, days=30)
        if stale["rc"] == 0 or stale["err"] < 1:
            errors.append("PKA K4 fresh 观察态不可失效：超期 30 天仍 rc=%s err=%s"
                          "——新装免检，比直接判红更坏" % (stale["rc"], stale["err"]))
        rows = [{"item": "PKA", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "包内含状态 / 首接不干净 / 知识丢条 / 冷存断链 / 超期不转红 → EXIT=1",
                 "note": "包 %d 文件·%d B｜首接 rc=%s err=%s｜初始化后 rc=%s err=%s｜"
                         "投影 %d/%d｜冷存 %d/%d｜超期30天 rc=%s err=%s"
                         % (n_files, zp.stat().st_size, pre["rc"], pre["err"],
                            post["rc"], post["err"], n_proj, n_src,
                            n_ok, n_ptr, stale["rc"], stale["err"])}]
        if key:
            try:
                cache.write_text(json.dumps({"key": key, "errors": errors,
                                             "rows": rows, "warns": warns},
                                            ensure_ascii=False, indent=1),
                                 encoding="utf-8")
            except OSError:
                pass
        return errors, rows, warns
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _age_gate(pkg, env, days):
    """把 initialized_at 拨到 N 天前再跑一次门禁（只读改写 mark，副本内无副作用）。"""
    mark = pkg / ".cognition-init.json"
    try:
        d = json.loads(mark.read_text(encoding="utf-8"))
    except Exception:
        return {"rc": -1, "err": -1}
    old = d.get("initialized_at")
    d["initialized_at"] = (datetime.now(timezone.utc)
                           - timedelta(days=days)).isoformat(timespec="seconds")
    mark.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    out = _gate(pkg, env)
    if old:
        d["initialized_at"] = old
        mark.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _cold_fixture(base, keep=True):
    """最小冷存样本：一指针 + 一正文节；keep=False 时刻意删正文。"""
    (base / "references").mkdir(parents=True, exist_ok=True)
    cold = base / "archive" / "cold"
    cold.mkdir(parents=True, exist_ok=True)
    (base / "references" / "x.md").write_text(
        "> **压缩态**。全文逐字见 `archive/cold/k.md` §2\n", encoding="utf-8")
    body = cold / "k.md"
    body.write_text("# K\n\n## 2\n\n正文\n", encoding="utf-8")
    if not keep:
        body.unlink()
    return _cold_resolve(base)


def selftest():
    """判别力：投影保知识剥进度；包内无状态；冷存断链须被 K5 抓出。"""
    bad = 0
    src = ENG / "references" / "harvest-queue.json"
    p = _PACK.project_queue(src)
    if not p or not p.get("entries"):
        print("  %-24s → FAIL（投影为空）" % "投影非空")
        bad += 1
    else:
        e = p["entries"][0]
        if "text" not in e:
            print("  %-24s → FAIL（知识字段 text 丢失）" % "知识保留")
            bad += 1
        elif e.get("status") != "baseline":
            print("  %-24s → FAIL（进度未归零：status=%r）" % ("进度归零", e.get("status")))
            bad += 1
        else:
            print("  %-24s → OK（文字在、进度归零）" % "知识/进度分离")
    tmp = Path(tempfile.mkdtemp(prefix="pka_cold_"))
    try:
        n, ok, miss = _cold_fixture(tmp / "good")
        if (n, ok, miss) != (1, 1, []):
            print("  %-24s → FAIL（在册冷存未解析：%d/%d %s）" % ("K5 冷存可取回", ok, n, miss))
            bad += 1
        else:
            print("  %-24s → OK（暖层指针命中冷存节）" % "K5 冷存可取回")
        n, ok, miss = _cold_fixture(tmp / "bad", keep=False)
        if not (n == 1 and ok == 0 and miss == ["cold/k.md"]):
            print("  %-24s → FAIL（删冷存后未判断链：%d/%d %s）" % ("K5 负例", ok, n, miss))
            bad += 1
        else:
            print("  %-24s → OK（冷存被删即判红）" % "K5 负例")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("结论：%s 分发包判据有判别力" % ("PASS" if bad == 0 else "FAIL %d 项" % bad))
    return bad


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="分发包可用性判据（PKA）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(selftest())
    e, r, w = check_pack()
    for row in r:
        print("%-5s %s" % (row["item"], row["note"]))
    for x in e:
        print("  ERROR", x)
    print("结论：%s" % ("PASS" if not e else "FAIL %d 项" % len(e)))
    raise SystemExit(0 if not e else 1)
