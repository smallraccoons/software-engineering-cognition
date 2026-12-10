#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""族名命名规范：把「命名」从文学判断变成**可判的索引设计**。

缺陷
----
R158 的 `cell_synth` 把命名槽位交给人，槽位里写着「凡 <对象> 处于 <关系> 时
必须 <不变量>」「至少 2 个别名」「写清迁移边界」。这些话都对，但**没有一条
是可判的**：族名填什么都算填了。结果（R158 实测）12 格全部 pending、named=0，
而人一旦急着清账，就会批量产出「判据自指体检」这类听起来很像机制、实则
只是把格坐标翻译成人话的名字——**为填格造族**。

第一性判断：族名不是标签，是**检索键**
------------------------------------
族名只有三个用途，凡不能服务这三个用途的名字都是无效名：
  ① 人可读地指代一个格坐标（读名即可想起格）
  ② 携带别名集，成为跨域检索的入口（症状词查不到时靠别名命中）
  ③ 声明迁移边界，告诉后来的域「这条能不能搬」
故规范不是审美，是**索引设计规范**，每条都能机检：

  N1 唯一性    与任何已有族名互不为子串；别名集与已有族名的别名集交集为空
               （同义族名＝同一个格两个键，检索会随机甩出一个）
  N2 非症状名  不得以症状/失败态为主词（漏/错/假绿/漂移/膨胀/打架…）。
               症状词是**检索词**，不是键：把症状写进族名，等于把「怎么查」
               和「查到了什么」混成一个字段，两者必然互相污染。
  N3 可别名    ≥2 个别名，且至少 1 个不是族名的字面子串（防止「判据自检 /
               判据体检 / 判据自查」三条同义改写冒充三个别名）
  N4 迁移边界  transfer_in / transfer_out 各 ≥1，且 transfer_out 必须点名
               「哪个域不适用、为什么」——这是「可迁移机制」与「本域小聪明」
               的唯一分界线
  N5 邻格分化  同对象侧或同关系侧已有族时，必须写 diff（与谁、差在哪）。
               不写 diff 的邻格新族，九成是格坐标分歧伪装成新机制
  N6 格内充分  该格判据数 ≥ min_criteria（单判据格不得成族）
  N7 无宿主名  族名与不变量句不得含具体文件名/项目名/轮号（R158 实测：
               宿主专名密度高的条目无法迁移，属实例泄漏）
  N2b 名词性   族名须是**机制名**（名词性），不得是**判据谓语**（"X 可解析"
               "X 判定"）。谓语句描述的是判据在测什么，不是机制是什么；
               把谓语当族名，等于让「怎么测」冒充「是什么」，检索时只能按
               测法查、按机制查不到。
  N8 格内同质  格内每条判据须与同格其它判据有词面交集；落单者报「疑异质」。
               这一条排在命名之前：**名字再规范，格错了就是给错的坐标起名**。
               R159 实测 CRITERION×JUDGE 的 μ/ν 算子判的是状态可达性，
               与其余 7 条的自证主题无一处词面交集。

判决三态：pass / need（可补，不判假）/ fail（已宣称成立但违反）
机器不断言「名字好不好听」，只断言「这个名字能不能当键」。
"""
import argparse
import json
import re
from pathlib import Path

MAP_REL = "archive/.mechanism-map.json"
IDX_REL = "archive/.criteria-index.json"

# 症状词：现象层的词。族名的主词落在这些词上 = 名字在描述病，不在描述药。
SYMPTOM = ("漏", "错", "假绿", "错位", "漂移", "膨胀", "堵塞", "失效", "打架",
           "不一致", "无人", "缺失", "过期", "失控", "静默", "返假", "吞",
           "越权", "重复", "空转", "断裂", "摇摆", "摆动")
# 宿主专名：出现即说明这条「机制」绑在了某个具体载体上
HOST = (re.compile(r"\.(py|md|json|jsonl|ts|tsx|xlsx|docx|pptx)\b"),
        re.compile(r"[A-Za-z]:[\\/]"), re.compile(r"\bR\d{2,3}\b"),
        re.compile(r"(?:浮世镜|人物志|floating_mirror|电科|投标|标书)"))

CJK = re.compile(r"[\u4e00-\u9fff]+")
MIN_N = 2
# 谓语式族名：以判断结果收尾的名字是判据句，不是机制名
PREDICATE = ("可解析", "可查", "判定", "在场", "齐全", "一致", "可复算",
             "不漂移", "不膨胀", "为真", "对齐", "对账")


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _entries(root):
    return (_load(Path(root) / MAP_REL, {}) or {}).get("entries") or []


def _cells(root):
    idx = _load(Path(root) / IDX_REL, {}) or {}
    out = {}
    for name, v in (idx.get("criteria") or {}).items():
        c = tuple(v.get("cell") or [])
        if len(c) == 2:
            out.setdefault(c, []).append(name)
    return out


def _bg(s):
    """中文 2–3 字 n-gram 集合（判词面交集的最小载体）。"""
    out = set()
    for seg in CJK.findall(s or ""):
        for n in (2, 3):
            for i in range(len(seg) - n + 1):
                out.add(seg[i:i + n])
    return out


def _substr_conflict(a, b):
    """两族名是否有包含关系（同族两名）。中文按 2 字窗口判，避免「上限/家族上限」
    这类正常包含被误报：要求包含方长度 ≥3 且被含方长度 ≥2 才算冲突。"""
    if not a or not b or a == b:
        return a == b
    if a in b or b in a:
        short = min(len(a), len(b))
        return short >= 2 and abs(len(a) - len(b)) >= 1
    return False


def lint(root, propose=None):
    """propose: {family, cell:[O,R], aliases:[..], transfer_in:[..],
                 transfer_out:[..], invariant:str, diff:str}

    返回 {verdict, rows:[{rule, level, why}]}。level ∈ pass/need/fail。
    """
    root = Path(root)
    ents = _entries(root)
    cells = _cells(root)
    p = dict(propose or {})
    fam = (p.get("family") or "").strip()
    cell = tuple(p.get("cell") or [])
    # 射程两档（R160 修正）：复检已成立的族时，同质性与充分性的单位是**本族成员**；
    # 只有"给格起名"（未给 members）时才退回「格内判据」。原实现一律取格内判据——
    # 而一个格里可以并存多个族（MM-08 判据自指体检 与 μ/ν 算子同在 CRITERION×JUDGE），
    # 拿整格当同质单位，会把合法并存的族判成异质，等于用"格"冒充"族"这个集合。
    given = bool(p.get("members"))
    if not given and len(cell) == 2:
        p["members"] = [{"name": n, "desc": str(
            ((_load(root / IDX_REL, {}) or {}).get("criteria") or {}).get(n, {}).get("desc") or "")}
            for n in (cells.get(cell) or [])]
    aliases = [a.strip() for a in (p.get("aliases") or []) if a and a.strip()]
    rows = []

    def add(rule, level, why):
        rows.append({"rule": rule, "level": level, "why": why})

    # N1 唯一性
    # 射程须排除自身：R159 实测，把"族名与自己"也当同名冲突，7 族全判 fail——
    # 判据的第一件事是别把自己算进被扫对象（MM-06 射程声明在判据自身上的复现）。
    others = [e for e in ents if (e.get("family") or "") != fam]
    dup = [e["family"] for e in others
           if _substr_conflict(fam, e.get("family") or "")]
    other_alias = {a for e in others for a in (e.get("aliases") or [])}
    clash = [a for a in aliases if a in other_alias]
    if dup or clash:
        add("N1", "fail", "与已有族名同族：%s%s"
            % (dup, ("；别名与别族重合：%s" % clash) if clash else ""))
    elif fam:
        add("N1", "pass", "族名与全部已有族名互不包含，别名集无重合")

    # N2 非症状名
    sym = [s for s in SYMPTOM if fam.endswith(s) or fam.startswith(s)]
    if sym:
        add("N2", "need", "族名以症状词「%s」起止：症状是检索词，不是键——"
                          "改写成机制名（对象+动作），症状词移入别名" % "/".join(sym))
    elif fam:
        add("N2", "pass", "族名主词是机制而非症状")

    # N3 可别名
    minus = [a for a in aliases if a != fam and a not in fam]
    if len(aliases) < 2:
        add("N3", "need", "别名 %d 个（需 ≥2）：单名机制在跨域检索时必然查不到" % len(aliases))
    elif not minus:
        add("N3", "need", "别名全是族名的字面改写（%s）：同义改写不算别名，"
                          "须至少 1 个**别域的叫法**" % "/".join(aliases[:3]))
    else:
        add("N3", "pass", "别名 %d 个，其中 %d 个非字面派生" % (len(aliases), len(minus)))

    # N4 迁移边界
    tin = p.get("transfer_in") or []
    tout = p.get("transfer_out") or []
    if not tin or not tout:
        add("N4", "need", "迁移边界未写（in=%d / out=%d）：不写 out 就无法区分"
                          "「可迁移机制」与「本域小聪明」" % (len(tin), len(tout)))
    elif not any(len(str(x)) >= 6 for x in tout):
        add("N4", "need", "transfer_out 太短（%s）：须点名哪个域不适用及为什么" % tout[:2])
    else:
        add("N4", "pass", "迁移边界 in=%d / out=%d，且 out 点名了不适用的域" % (len(tin), len(tout)))

    # N5 邻格分化
    near = [e["family"] for e in ents
            if e.get("cell") == list(cell)
            or (len(cell) == 2 and e.get("cell")
                and (e["cell"][0] == cell[0] or e["cell"][1] == cell[1]))]
    if near and not (p.get("diff") or "").strip():
        add("N5", "need", "邻格已有族 %s，须写 diff（与谁、差在哪）："
                          "不写 diff 的邻格新族多为格坐标分歧冒充新机制" % near[:4])
    elif near:
        add("N5", "pass", "邻格族 %s 已写 diff" % near[:3])
    else:
        add("N5", "pass", "同对象/同关系侧无已有族，无需分化声明")

    # N2b 名词性
    if fam and fam.endswith(PREDICATE):
        add("N2b", "need", "族名以谓语收尾（「%s」）：这是判据在测什么，不是机制是什么。"
                           "改成名词性机制名（如「边闭合」「入口落盘」），谓语留作 desc"
            % fam[-4:])
    elif fam:
        add("N2b", "pass", "族名是名词性机制名，非判据谓语")

    # N6 聚族充分性：单位是「本族成员」还是「格内判据」，取决于是否给了 members
    n = len(p.get("members") or []) if given else len(cells.get(cell) or [])
    unit = "本族成员" if given else "该格判据"
    if n < MIN_N:
        add("N6", "fail", "%s仅 %d 条（需 ≥%d）：单判据成不了可迁移机制"
            "（为填格造族＝造假）" % (unit, n, MIN_N))
    else:
        add("N6", "pass", "%s %d 条，够聚族" % (unit, n))

    # N8 族内同质（有判据明细才判）
    members = p.get("members") or []
    if len(members) >= 2:
        sets = {m["name"]: _bg(m.get("desc") or "") for m in members}
        lone = []
        for nm, st in sets.items():
            others = [x for k, x in sets.items() if k != nm]
            if others and not any(st & o for o in others):
                lone.append(nm)
        if lone:
            # 判 need 不判 fail（R160 修正）：词面交集测的是「措辞是否重叠」，
            # 而族内同质问的是「是否实现同一机制」。同一个机制完全可以用不同措辞
            # 实现（"SKILL 派生块与渲染一致" vs "operators 声明与实现算子集一致"），
            # 词面为空只构成**证据不足**，不构成异质证明。判 fail 会逼人往 desc 里
            # 塞共同词去迁就判据——那是把措辞改到合规，不是把族分清（造假达标）。
            add("N8", "need", "%s里有 %d 条与同族其它成员无任何词面交集：疑异质或措辞未统一。"
                              "判据只报证据不足，须人工确认——若确同族，在 desc 写明共同的"
                              "机制词（不是同义词堆砌）；若不同族，拆出或改族：%s"
                % (unit, len(lone), lone[:4]))
        else:
            add("N8", "pass", "%s %d 条两两有词面交集，同质" % (unit, len(members)))
    else:
        add("N8", "undecidable", "未提供判据明细，同质性不可判（不得计通过）")

    # N7 无宿主名
    blob = fam + " " + str(p.get("invariant") or "") + " " + " ".join(aliases)
    hits = [pat.pattern for pat in HOST if pat.search(blob)]
    if hits:
        add("N7", "fail", "族名/不变量含宿主专名（%d 处）：宿主专名密度高的条目"
                          "无法迁移，属实例泄漏" % len(hits))
    else:
        add("N7", "pass", "族名与不变量不含文件名/项目名/轮号")

    lv = {r["level"] for r in rows}
    verdict = "fail" if "fail" in lv else ("need" if "need" in lv else "pass")
    return {"family": fam, "cell": list(cell), "verdict": verdict, "rows": rows}


def _cli():
    ap = argparse.ArgumentParser(description="族名命名规范机检（N1–N7）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--propose", help="拟议 JSON 文件（含 family/cell/aliases/...）")
    ap.add_argument("--family")
    ap.add_argument("--cell", help="OBJ,REL")
    a = ap.parse_args()
    if a.propose:
        p = _load(a.propose, {})
    elif a.family:
        p = {"family": a.family,
             "cell": [x.strip() for x in (a.cell or "").split(",") if x.strip()]}
    else:
        raise SystemExit("需 --propose 或 --family")
    r = lint(a.root, p)
    print("%s [%s] → %s" % (r["family"], "×".join(r["cell"]), r["verdict"]))
    for x in r["rows"]:
        print("  %-3s %-5s %s" % (x["rule"], x["level"], x["why"]))


if __name__ == "__main__":
    _cli()
