#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""growth_verification · 承重吸收生长验证契约（R413）。

## 第一性（用户 R413 方向）

用户方向：元层吸收（absorption_audit 把世界知识子机理定级 L0–L5）应带着到实践吸收——
世界观/方法论指导实践，形成闭环。生长验证要像物理学：做出假设，用实验方法验证。

真缺口：absorption_audit 把承重机理定级到 L3+/L5 回流，但 L5 回流是"锚点式事后补证"，
不是"可证伪生长假设 → 实验验证 → 追踪到 verified/falsified"的契约。specimens（实验床：
人给输入、机器实跑）＋ falsifier 文化（cognitive_bootstrap B3：不可证伪不得入库）俱在，
却没接到吸收生长上。

## 契约（每条承重吸收 bearing=True 须携带）

  hypothesis  可证伪生长假设——"若此吸收真承重，则实践中[可观测量]应成立"
              （不可证伪＝不得入库，同 B3）
  experiment  实验验证法——specimens 样本 id／实践测量／门禁判据名（裁定须非空）
  state       pending | verified | falsified（追踪到终态）
  evidence    验证证据（verified/falsified 必填，不预支）
  evidence_grade  证据分等（R419 裁决A 诚实分等）：mechanism 机制验证（selftest/
              内部实跑读数）| practice 实践验证（实践测量/specimens --run/真实任务
              成果）| external 外部验证（外部验收）。未分等默认 mechanism（诚实默认：
              无证据不声称更高等级）；视图只报分布数，不新增判红。
              判别子注记（分级边界）：自测/内部自证＝mechanism；标本实验(specimens --run)/
              真实任务测量＝practice；外部验收＝external。

  修正接口 --modify：修正 hypothesis/experiment/evidence 文本（R416 生命周期补全——
              误登记有合法修正路径，不逼旁路直改源）。state 不可改写：终态变更
              只走 adjudicate（裁定历史不可重写）；modified_at 留痕与裁定时刻区分。

## 判据量（对齐缺陷量）

  GROWTH_MISSING   承重吸收未登记生长验证              → WARN（生长性缺口，同 unclosed）
  GROWTH_PENDING   生长假设已登记未裁终态              → WARN（到期未裁定）
  GROWTH_FALSIFIED 生长假设被证伪→承重主张受威胁须复审 → WARN（surfaced＋索取复审，不静默）
  GROWTH_ORPHAN    生长验证指向不存在的子机理          → WARN（孤儿记录）
  GROWTH_BROKEN    裁了终态却未给实验验证法            → ERROR（裁而无证＝契约断）

## SOP（G1–G6）

  G1 declare   --add 为承重吸收登记生长假设＋实验验证法（不可证伪假设拒收）
  G2 experiment 实跑实验（specimens --run／实践测量）取读数
  G3 adjudicate --verify/--falsify 按读数裁定，附 evidence（终态须 evidence＋experiment 非空）
  G4 reconcile 门禁对账：missing/pending/falsified/orphan/broken
  G5 reflow    falsified→回流 absorption_audit 复审承重主张；verified→L5 闭环证据（实践吸收闭环）
  G6 selfproof 负例须被抓（裁而无证／孤儿／不可证伪假设全判红）

## 实验方法（双实验床，R414 17/17 实证）

每条假设宜至少两类独立可观测量支撑（R414 实证模式；注：adjudicate 只查
              evidence/experiment 非空，双实验床属方法论指引非硬约束——诚实声明 say-do）：
  ① 负例注入床——合成反例样本注入机制，须被抓判红。机制不消费或
     判别力退化时此床暴露（验「判据是活的」）；
  ② 真实数据消费床——判据实现体对现行注册表/台账/账本实跑，须 0 error。
     约束未被真消费时此床暴露倒挂/缺登/假引用（验「判据被用了」）。
单床不足：仅负例只证判别力（可能空转 alive），仅真实数据只证表象
（可能未被消费）。两床合璧＝假设可证伪且验证可复跑。

## 反通胀边界

  本机制只对账"生长验证是否登记与裁定"，不替人裁定假设语义真伪（属 META/MANUAL）；
  missing/pending/falsified 报 WARN 不报 ERROR（生长性维度，不冒充全覆盖）；
  falsified 须 surfaced 索取复审，静默＝甩锅；裁而无证＝契约断（判红）。
  消费 absorption_audit（承重清单单一源）＋本注册表，不另立吸收真值（无双轨）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

REG_REL = "archive/governance/growth-verification.json"   # 源：生长验证注册表（CLI 写）
ABS_REL = "archive/.absorption-audit.json"                 # 消费：吸收审计（承重清单单一源）
VIEW_REL = "archive/.growth-verification.json"             # 派生：对账视图
STATES = ("pending", "verified", "falsified")
GRADES = ("mechanism", "practice", "external")  # R419 证据分等（裁决A：诚实分等只报数不判红）
SOP = (
    ("G1", "declare", "为承重吸收登记可证伪生长假设＋实验验证法（--add）"),
    ("G2", "experiment", "实跑实验（specimens --run／实践测量）取读数"),
    ("G3", "adjudicate", "按读数裁 verified/falsified 附 evidence＋evidence_grade（--verify/--falsify --grade）"),
    ("G4", "reconcile", "门禁对账：missing/pending/falsified/orphan/broken"),
    ("G5", "reflow", "falsified→回流吸收审计复审；verified→L5 闭环证据"),
    ("G6", "selfproof", "负例须被抓（裁而无证／孤儿／不可证伪假设判红）"),
)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _eng(root, rel):
    return Path(root) / rel


def _load(root, rel):
    p = _eng(root, rel)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _src_hash(root):
    h = hashlib.sha256()
    for rel in (REG_REL, ABS_REL):
        p = _eng(root, rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def _bearing_claims(root):
    """承重清单：吸收审计视图里全部 bearing=True 子机理（单一源，不另立）。"""
    absd = _load(root, ABS_REL)
    out = []
    if absd:
        for s in absd.get("systems") or []:
            for c in s.get("claims") or []:
                if c.get("bearing"):
                    out.append((s.get("name", ""), c.get("sub", "")))
    return out


def _grade_dist(verified):
    """R419：verified 条目的证据分等分布（未分等默认 mechanism——诚实默认）。"""
    gd = {g: 0 for g in GRADES}
    for r in verified:
        g = r.get("evidence_grade") or "mechanism"
        gd[g] = gd.get(g, 0) + 1
    return gd


# R468 认知→GV 映射（absorbed 验证环消费前置）：台账认知号形态＋解析校验。
_COGNITION_ID_RE = re.compile(r"^[NMDCR]-\d{1,4}$")


def _parse_cognitions(val):
    """解析逗号分隔台账认知号 → (去重列表|None, err)。非法号 → (None, err) 拒收。"""
    if val is None:
        return None, None
    ids, seen = [], set()
    for tok in str(val).replace("，", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        if not _COGNITION_ID_RE.match(tok):
            return None, "cognitions 只认台账认知号 [NMDCR]-数字（收到：%s）——映射种子须真认知号" % tok
        if tok not in seen:
            seen.add(tok)
            ids.append(tok)
    return ids, None


def build(root=None):
    """对账：承重清单 × 生长验证注册表 → 覆盖/缺口/孤儿/断约。"""
    root = Path(root or DEFAULT_ROOT)
    reg = _load(root, REG_REL) or {"entries": []}
    entries = reg.get("entries") or []
    bearing = _bearing_claims(root)
    bearing_set = set(bearing)
    by_key = {(e.get("system", ""), e.get("sub", "")): e for e in entries}
    verified, pending, falsified, missing, orphan, broken = [], [], [], [], [], []
    for key in bearing:
        e = by_key.get(key)
        if not e:
            missing.append({"system": key[0], "sub": key[1]})
            continue
        st = e.get("state", "pending")
        rec = {"system": key[0], "sub": key[1], "state": st,
               "hypothesis": e.get("hypothesis", ""), "experiment": e.get("experiment", ""),
               "evidence": e.get("evidence", ""),
               "evidence_grade": e.get("evidence_grade") or "mechanism",
               "cognitions": e.get("cognitions") or []}
        if st == "verified":
            verified.append(rec)
        elif st == "falsified":
            falsified.append(rec)
        else:
            pending.append(rec)
    for key, e in by_key.items():
        if key not in bearing_set:
            orphan.append({"system": key[0], "sub": key[1], "state": e.get("state", "pending")})
    for e in entries:
        st = e.get("state", "pending")
        if st in ("verified", "falsified") and not (e.get("experiment") or "").strip():
            broken.append({"system": e.get("system", ""), "sub": e.get("sub", ""),
                           "state": st, "why": "裁了终态却未给实验验证法（裁而无证）"})
    # R416 死引用绊线：experiment 自由文本引用 scripts/*.py，脚本删/改名后不可检出——
    # 抽取＋存在性检查，死引用报 WARN（轻量绊线非 ERROR；修后实验仍可复跑）。
    dead_refs = []
    _SCRIPT_REF = re.compile(r"scripts[/\\][\w][\w./\\-]*\.py")
    for e in entries:
        for m in _SCRIPT_REF.findall(e.get("experiment") or ""):
            rel = m.replace("\\", "/")
            if not (root / rel).exists():
                dead_refs.append({"system": e.get("system", ""), "sub": e.get("sub", ""), "ref": rel})
    return {
        "schema": 1, "role": "derived",
        "why": "R413 生长验证契约：承重吸收×可证伪生长假设×实验验证→追踪 verified/falsified（物理学假设→实验）",
        "protocol": {"sop": [{"step": s, "name": n, "meaning": m} for s, n, m in SOP],
                     "states": list(STATES),
                     "grades": list(GRADES),
                     "boundary": "只对账登记与裁定，不替人裁假设语义真伪；missing/pending/falsified 报 WARN 不报 ERROR；evidence_grade 诚实分等（R419）：未分等默认 mechanism 级，分布只报数不判红"},
        "bearing_total": len(bearing),
        "coverage": {"verified": len(verified), "pending": len(pending),
                     "falsified": len(falsified), "missing": len(missing), "orphan": len(orphan)},
        "grade_distribution": _grade_dist(verified),
        "verified": verified, "pending": pending, "falsified": falsified,
        "missing": missing, "orphan": orphan, "broken": broken,
        "dead_refs": dead_refs,
        "src_hash": _src_hash(root),
    }


def cognition_map(root=None):
    """R468 认知→GV 映射（absorbed 验证环消费前置）：verified 条目 cognitions → 映射表。

    返回 {认知号: {"grades": [证据分等…], "refs": ["system/sub", …]}}。
    只读注册表源（不经派生视图）；只计 state=verified（falsified 不算验证）；
    未分等默认 mechanism（诚实默认，与 build 一致）。分等去重列出不排序——
    消费方（absorption_depth）自行过滤（practice＝SOP 门槛），本函数不代消费方作值裁。
    """
    root = Path(root or DEFAULT_ROOT)
    reg = _load(root, REG_REL) or {"entries": []}
    out = {}
    for e in reg.get("entries") or []:
        if e.get("state") != "verified":
            continue
        grade = e.get("evidence_grade") or "mechanism"
        for cid in e.get("cognitions") or []:
            rec = out.setdefault(cid, {"grades": [], "refs": []})
            if grade not in rec["grades"]:
                rec["grades"].append(grade)
            rec["refs"].append("%s/%s" % (e.get("system", ""), e.get("sub", "")))
    return out


def validate(plan):
    """判据：broken→ERROR；missing/pending/falsified/orphan→WARN。"""
    errors, warnings = [], []
    for b in plan.get("broken") or []:
        errors.append("生长验证断约：%s/%s 裁为 %s 却未给实验验证法（裁而无证）"
                      % (b.get("system"), b.get("sub"), b.get("state")))
    miss = plan.get("missing") or []
    if miss:
        warnings.append("承重吸收生长验证缺登 %d 条（如 %s）——须 --add 登记可证伪生长假设＋实验验证法"
                        % (len(miss), "、".join("%s/%s" % (m["system"], m["sub"]) for m in miss[:4])))
    pend = plan.get("pending") or []
    if pend:
        warnings.append("生长验证待裁 %d 条（如 %s）——须实跑实验裁 verified/falsified，不预支"
                        % (len(pend), "、".join("%s/%s" % (m["system"], m["sub"]) for m in pend[:4])))
    fals = plan.get("falsified") or []
    if fals:
        warnings.append("生长假设被证伪 %d 条（如 %s）——承重主张受威胁，须复审吸收深度而非静默"
                        % (len(fals), "、".join("%s/%s" % (m["system"], m["sub"]) for m in fals[:4])))
    orph = plan.get("orphan") or []
    if orph:
        warnings.append("生长验证孤儿 %d 条（登记了但承重清单无此子机理，须复核注册表）：%s"
                        % (len(orph), "、".join("%s/%s" % (m["system"], m["sub"]) for m in orph[:4])))
    dead = plan.get("dead_refs") or []
    if dead:
        warnings.append("生长验证实验死引用 %d 条（脚本删/改名致实验不可复跑，--modify 修正 experiment）：%s"
                        % (len(dead), "、".join("%s/%s→%s" % (d["system"], d["sub"], d["ref"]) for d in dead[:4])))
    return errors, warnings


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = _load(root, VIEW_REL)
    if cur is None:
        if _eng(root, VIEW_REL).exists():
            # R416 造假面修复：文件在但解析不了＝视图损坏（非「未生成」）——判红，不降级 WARN
            errors.append("生长验证视图损坏：%s 存在但无法解析（非「未生成」，须 --write 重派生或删重建）" % VIEW_REL)
            rows.append({"item": "GV", "level": "体检位", "doc": "损坏",
                         "guard": "ERROR", "note": "视图存在但无法解析"})
            return errors, warnings, rows
        warnings.append("生长验证视图未生成：须 python scripts/growth_verification.py --write")
        rows.append({"item": "GV", "level": "体检位", "doc": "未生成",
                     "guard": "WARN", "note": "缺 " + VIEW_REL})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    if cur.get("src_hash") != _src_hash(root):
        errors.append("生长验证视图陈旧：src_hash 不等于现行注册表/吸收审计（须 --write）")
    elif cur != build(root):
        # R416 造假面修复：hash 相符而内容不符＝疑手改派生层（build 确定性，无时间戳字段）
        errors.append("生长验证视图内容不与重算一致（hash 相符而内容不符，疑手改派生层，须 --write 重派生）")
    cov = cur.get("coverage") or {}
    rows.append({"item": "GV", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（裁而无证/视图陈旧）；缺登/待裁/证伪/孤儿报 WARN",
                 "note": "生长验证：承重 %d / verified %d / 待裁 %d / 证伪 %d / 缺登 %d / 孤儿 %d；证据分等 %s（R419 诚实分等：只报数不判红）"
                         % (cur.get("bearing_total", 0), cov.get("verified", 0), cov.get("pending", 0),
                            cov.get("falsified", 0), cov.get("missing", 0), cov.get("orphan", 0),
                            "/".join("%s=%d" % (g, (cur.get("grade_distribution") or {}).get(g, 0)) for g in GRADES))})
    return errors, warnings, rows


def _reg_load(root):
    reg = _load(root, REG_REL)
    if reg is None:
        reg = {"schema": 1,
               "note": "R413 生长验证契约注册表：承重吸收×可证伪生长假设×实验验证→verified/falsified（源，CLI 写）",
               "entries": []}
    return reg


def _reg_save(root, reg):
    p = _eng(root, REG_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def add(root, system, sub, hypothesis, experiment, cognitions=None):
    """G1 声明：登记生长验证。不可证伪假设（空）或无实验验证法拒收。

    R468：cognitions（逗号分隔台账认知号）＝认知→GV 映射种子——登记即落盘，
    供 absorption_depth 消费（验证环合拢·脱钩修复）。非法号拒收。
    """
    if not (hypothesis or "").strip():
        return False, "生长假设不可为空（不可证伪不得入库，同 B3）"
    if not (experiment or "").strip():
        return False, "实验验证法不可为空（裁定须有实验，裁而无证判红）"
    cog_ids, cog_err = _parse_cognitions(cognitions)
    if cog_err:
        return False, cog_err
    reg = _reg_load(root)
    entries = reg.get("entries") or []
    for e in entries:
        if (e.get("system"), e.get("sub")) == (system, sub):
            e.update({"hypothesis": hypothesis, "experiment": experiment,
                      "state": "pending", "evidence": "", "at": _now()})
            if cognitions is not None:
                e["cognitions"] = cog_ids
            _reg_save(root, reg)
            return True, "updated %s/%s → pending" % (system, sub)
    new_e = {"system": system, "sub": sub, "hypothesis": hypothesis,
             "experiment": experiment, "state": "pending", "evidence": "", "at": _now()}
    if cognitions is not None:
        new_e["cognitions"] = cog_ids
    entries.append(new_e)
    reg["entries"] = entries
    _reg_save(root, reg)
    return True, "added %s/%s → pending" % (system, sub)


def adjudicate(root, system, sub, state, evidence, grade=None):
    """G3 裁定：verified/falsified 须 evidence＋experiment 非空（不预支、裁而有证）。

    R419 裁决A：grade=evidence_grade 分等（mechanism|practice|external）；未给 grade
    时不动既有分等（build 侧默认 mechanism——诚实默认，无证据不声称更高等级）。
    """
    if state not in ("verified", "falsified"):
        return False, "state 只认 verified/falsified"
    if not (evidence or "").strip():
        return False, "裁定须附 evidence（不预支）"
    if grade is not None and grade not in GRADES:
        return False, "evidence_grade 只认 %s（R419 分等）" % "/".join(GRADES)
    reg = _reg_load(root)
    for e in reg.get("entries") or []:
        if (e.get("system"), e.get("sub")) == (system, sub):
            if not (e.get("experiment") or "").strip():
                return False, "裁定须实验验证法非空（先补 experiment）"
            e.update({"state": state, "evidence": evidence, "at": _now()})
            if grade is not None:
                e["evidence_grade"] = grade
            _reg_save(root, reg)
            return True, "%s/%s → %s%s" % (system, sub, state,
                                           ("[%s]" % grade) if grade else "")
    return False, "%s/%s 未登记（先 --add）" % (system, sub)


def modify(root, system, sub, hypothesis=None, experiment=None, evidence=None,
           cognitions=None):
    """R416 生命周期补全：修正条目的 hypothesis/experiment/evidence 文本。

    边界（防留痕破坏）：
    - state 不可改（终态变更只走 adjudicate——裁定历史不可改写）；
    - hypothesis/experiment 改了须非空（同 add 契约：不可证伪不得入库）；
    - 终态条目的 evidence 不得改成空（G3：裁而无证＝契约断）；
    - cognitions（R468 认知→GV 映射）：种子号非法即拒——映射须真认知号；
    - modified_at 留痕（与 at＝裁定时刻区分）。
    """
    reg = _reg_load(root)
    for e in reg.get("entries") or []:
        if (e.get("system"), e.get("sub")) == (system, sub):
            if hypothesis is not None:
                if not hypothesis.strip():
                    return False, "hypothesis 不可为空（不可证伪不得入库，同 B3）"
                e["hypothesis"] = hypothesis
            if experiment is not None:
                if not experiment.strip():
                    return False, "实验验证法不可为空（裁定须有实验）"
                e["experiment"] = experiment
            if evidence is not None:
                if e.get("state") in ("verified", "falsified") and not evidence.strip():
                    return False, "裁而无证＝契约断：终态条目 evidence 不得为空"
                e["evidence"] = evidence
            if cognitions is not None:
                cog_ids, cog_err = _parse_cognitions(cognitions)
                if cog_err:
                    return False, cog_err
                e["cognitions"] = cog_ids
            e["modified_at"] = _now()
            _reg_save(root, reg)
            return True, "modified %s/%s" % (system, sub)
    return False, "%s/%s 未登记（不可修改）" % (system, sub)


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "archive" / "governance").mkdir(parents=True, exist_ok=True)
        absd = {"systems": [{"name": "K", "claims": [
            {"sub": "c1", "bearing": True}, {"sub": "c2", "bearing": True},
            {"sub": "c3", "bearing": False}]}]}
        (root / ABS_REL).write_text(json.dumps(absd), encoding="utf-8")
        # 正例：登记＋裁定 c1 verified（带实验）
        okk, _ = add(root, "K", "c1", "若承重则实践 X 应成立", "specimen:gv-c1")
        rep(okk, "正例 --add 成功")
        okk, _ = adjudicate(root, "K", "c1", "verified", "specimen gv-c1 实跑通过")
        rep(okk, "正例 --verify 成功")
        plan = build(root)
        rep(plan["coverage"]["verified"] == 1, "正例 verified=1")
        rep(plan["coverage"]["missing"] == 1, "正例 missing=1（c2）")
        e, w = validate(plan)
        rep(not e, "正例 0 error（c1 裁而有证）")
        rep(any("生长验证缺" in x for x in w), "负例 缺登报 WARN")
        # 负例：裁而无证（state=verified 但 experiment 空）→ ERROR
        reg = _reg_load(root)
        reg["entries"].append({"system": "K", "sub": "c2", "hypothesis": "H", "experiment": "",
                               "state": "verified", "evidence": "e", "at": _now()})
        _reg_save(root, reg)
        e2, _ = validate(build(root))
        rep(any("裁而无证" in x for x in e2), "负例 裁而无证判 ERROR")
        # 负例：不可证伪假设（--add 空 hypothesis）拒收
        okk, _ = add(root, "K", "c9", "", "exp")
        rep(not okk, "负例 不可证伪假设拒收")
        # 负例：孤儿（登记了但承重清单无）
        reg = _reg_load(root)
        reg["entries"].append({"system": "K", "sub": "ghost", "hypothesis": "H", "experiment": "e",
                               "state": "pending", "evidence": "", "at": _now()})
        _reg_save(root, reg)
        _, w3 = validate(build(root))
        rep(any("孤儿" in x for x in w3), "负例 孤儿记录被抓")
        # R416 生命周期补全：modify（state 不可改写；文本修正须校验＋留痕）
        okk, _ = modify(root, "K", "nope", hypothesis="H")
        rep(not okk, "负例 modify 不存在条目被拒")
        okk, _ = modify(root, "K", "c1", experiment="specimen:gv-c1-v2")
        rep(okk, "正例 --modify 修正 experiment 成功")
        reg2 = _reg_load(root)
        c1e = [e for e in reg2["entries"] if e.get("sub") == "c1"][0]
        rep(c1e.get("experiment") == "specimen:gv-c1-v2" and c1e.get("state") == "verified",
            "正例 modify 落盘且 state 不可改写")
        # R416 视图一致性加固＋死引用绊线
        vp = root / "archive" / ".growth-verification.json"
        vp.write_text("{corrupted json", encoding="utf-8")
        e3, _w3, _r3 = check(root)
        rep(any("损坏" in x for x in e3), "负例 损坏视图判红（不降级 WARN）")
        fresh0 = build(root)
        tampered = dict(fresh0)
        tampered["bearing_total"] = 999
        vp.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
        e4, _w4, _r4 = check(root)
        rep(any("不与重算一致" in x for x in e4), "负例 内容篡改判红（关造假面）")
        add(root, "K", "deadref", "若引用真实则实验可复跑",
            "python scripts/nonexistent_xyz_r416.py --selftest")
        d3 = build(root)
        rep(any(d["ref"].endswith("nonexistent_xyz_r416.py") for d in d3.get("dead_refs") or []),
            "负例 死引用被抓")
        # R419 证据分等（裁决A：诚实分等只报数，不新增判红）
        absd2 = {"systems": [{"name": "K", "claims": [
            {"sub": "c1", "bearing": True}, {"sub": "c2", "bearing": True},
            {"sub": "c3", "bearing": False}, {"sub": "c4", "bearing": True}]}]}
        (root / ABS_REL).write_text(json.dumps(absd2), encoding="utf-8")
        add(root, "K", "c4", "若实践测量则读数 Y 应成立", "实践测量:R419-selftest")
        okk, _m4 = adjudicate(root, "K", "c4", "verified", "实践测量读数 Y 成立", grade="practice")
        rep(okk, "正例 --grade practice 裁定成功")
        gp = build(root)
        rep((gp.get("grade_distribution") or {}).get("practice") == 1, "正例 practice 级计入分布")
        rep((gp.get("grade_distribution") or {}).get("mechanism") >= 2, "正例 未分等默认 mechanism 级（诚实默认）")
        okk2, _m5 = adjudicate(root, "K", "c4", "verified", "e", grade="foo")
        rep(not okk2, "负例 非法 evidence_grade 被拒")
        # R468 认知→GV 映射（验证环消费前置·种子须真认知号·唯 verified 算验证）
        okk, _m6 = add(root, "K", "c6", "若登记则映射可见", "specimen:gv-c6",
                       cognitions="N-200, M-200")
        rep(okk, "正例 --add cognitions 登记成功")
        c6e = [e for e in _reg_load(root)["entries"] if e.get("sub") == "c6"][0]
        rep(c6e.get("cognitions") == ["N-200", "M-200"],
            "正例 cognitions 落盘（去重·逗号带空格容忍）")
        okk, _m7 = modify(root, "K", "c4", cognitions="X-1")
        rep(not okk, "负例 非法认知号被拒（映射种子须真认知号）")
        okk, _m8 = modify(root, "K", "c4", cognitions="N-100,M-100,M-101")
        rep(okk, "正例 --modify cognitions 修正成功（留痕）")
        cm = cognition_map(root)
        rep((cm.get("M-101") or {}).get("grades") == ["practice"],
            "正例 cognition_map：verified[practice] 映射计入（c4）")
        rep(bool((cm.get("N-100") or {}).get("refs")),
            "正例 cognition_map：refs 可溯源 system/sub")
        rep("N-200" not in cm, "负例 cognition_map 不计 pending（唯 verified 算验证）")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--add", nargs=2, metavar=("SYSTEM", "SUB"))
    ap.add_argument("--hypothesis", default="")
    ap.add_argument("--experiment", default="")
    ap.add_argument("--verify", nargs=2, metavar=("SYSTEM", "SUB"))
    ap.add_argument("--falsify", nargs=2, metavar=("SYSTEM", "SUB"))
    ap.add_argument("--modify", nargs=2, metavar=("SYSTEM", "SUB"))
    ap.add_argument("--evidence", default="")
    ap.add_argument("--grade", default=None, choices=list(GRADES),
                    help="证据分等（R419）：mechanism|practice|external；未给默认 mechanism 级")
    ap.add_argument("--cognitions", default="",
                    help="R468 认知→GV 映射：逗号分隔台账认知号（如 N-282,M-201）"
                         "——验证条目映射到台账认知，供 absorption_depth 消费（验证环合拢）")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.add:
        okk, msg = add(a.root, a.add[0], a.add[1], a.hypothesis, a.experiment,
                       a.cognitions or None)
        print(msg)
        return 0 if okk else 1
    if a.verify:
        okk, msg = adjudicate(a.root, a.verify[0], a.verify[1], "verified", a.evidence, a.grade)
        print(msg)
        return 0 if okk else 1
    if a.falsify:
        okk, msg = adjudicate(a.root, a.falsify[0], a.falsify[1], "falsified", a.evidence, a.grade)
        print(msg)
        return 0 if okk else 1
    if a.modify:
        okk, msg = modify(a.root, a.modify[0], a.modify[1],
                          a.hypothesis or None, a.experiment or None,
                          a.evidence or None, a.cognitions or None)
        print(msg)
        return 0 if okk else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(a.root, VIEW_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        cov = d["coverage"]
        gd = d.get("grade_distribution") or {}
        print("生长验证：承重 %d / verified %d / 待裁 %d / 证伪 %d / 缺登 %d / 孤儿 %d；分等 %s；err=%d warn=%d"
              % (d["bearing_total"], cov["verified"], cov["pending"], cov["falsified"],
                 cov["missing"], cov["orphan"],
                 "/".join("%s=%d" % (g, gd.get(g, 0)) for g in GRADES), len(e), len(w)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
