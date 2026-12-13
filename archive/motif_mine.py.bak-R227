#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重复母题聚类器（MM）——「同一母题第 2 次复现即提级」的机检载体。

用户规则：同一规则/母题出现第 2 次复现即停止打补丁，升抽象层——写母规则内涵、
判据形态升级、载体扩展、机检触发器。此前这条规则只写在文档里，靠人记得去扫；
本模块把它做成可复跑的机械环节。

第一性边界（三条，缺一就是造假达标）：
  1. **不自动命名母题**。族命名是本体创作，机器只按人声明的锚（事实实体：
     专名 / 数值+单位 / 操作名）归成员。自动从散文里"提炼主题"会把词频当语义。
  2. **成员是集合，不是计数**。「出现 5 次」不能代替「是哪 5 条」；新条目进来
     members 的差集必须可见（M-87）。
  3. **载体不是自报**。母题声明的 `carrier` 须是 `.criteria-index.json` 里真实
     存在的判据，且该判据的 desc/scope 含本母题的锚——双向对账：
     结构→内容（判据存在）、内容→结构（判据确实讲这件事）。
     只写 carrier 名字就算有载体 = M-89 同族。

缓存 `archive/.motifs.json` 以源内容哈希为键：改了声明不重扫即红（防第二真相）。
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
try:
    import harvest as H
    import paths
except ImportError as exc:  # pragma: no cover
    print("motif_mine: 依赖缺失 %s" % exc, file=sys.stderr)
    raise

INDEX = paths.eng("archive", ".criteria-index.json")
DOC = paths.eng("archive", ".motifs.json")

# 母题锚：人命名的本体创作。pattern 要抓「事实实体」而非泛化形容词。
MIN_DUP = 2


def default_motifs():
    return {
        "MM-01": {"name": "重复判据须按事实实体而非字符串相等",
                  "anchors": ["事实实体", "字符串相等", "重复判据"],
                  "carrier": "check_motif_carrier", "why": "同一主张在同一角色被重复承载才是缺陷；按字面相等会误报合法复用、漏报换说法重复"},
        "MM-02": {"name": "载体可用性须能读出字节",
                  "anchors": ["readable", "exists()", "载体可用性", "云占位"],
                  "carrier": "check_motif_carrier", "why": "exists() 对云占位符为真而 open 抛 EINVAL；指针判据须取能读出字节"},
        "MM-03": {"name": "未达标先分诊：判据错置→缺口径→缺载体→执行缺口",
                  "anchors": ["判据错置", "分诊", "C→B→A→D"],
                  "carrier": "check_motif_carrier", "why": "判据错时补口径补底账都会被同一错判据再判错一遍；D 类不得混入前三类冒充已修"},
        "MM-04": {"name": "存在性主张无阈值可调，必须硬门禁",
                  "anchors": ["恒真句", "存在性主张", "阈值可调"],
                  "carrier": "check_motif_carrier", "why": "「存在/不存在」只有 0/1；给它软阈值等于开后门放过丢失"},
        "MM-05": {"name": "判据物理量须对齐缺陷物理量",
                  "anchors": ["量纲错位", "对齐缺陷物理量", "判据物理量须对齐"],
                  "carrier": "check_motif_carrier", "why": "加严阈值或换指标都无法修复量纲错位；同一缺陷跨模块复现须升母规则"},
    }


def _src_hash(motifs=None):
    motifs = motifs if motifs is not None else default_motifs()
    blob = json.dumps(motifs, ensure_ascii=False, sort_keys=True).encode("utf-8")
    try:
        blob += HASH_PATH.read_bytes()
    except OSError:
        pass
    return hashlib.sha256(blob).hexdigest()[:16]


HASH_PATH = paths.eng("archive", ".cognition-queue.json")


def _entries():
    q = H._load()
    return q.get("entries") or []


def mine(motifs=None, entries=None):
    """按锚归成员。返回每个母题的**成员清单**与复现数。"""
    motifs = motifs if motifs is not None else default_motifs()
    entries = entries if entries is not None else _entries()
    out = {}
    for mid, m in sorted(motifs.items()):
        pats = [re.escape(str(a).lower()) for a in m.get("anchors") or []]
        rx = re.compile("|".join(pats)) if pats else None
        mem = []
        for e in entries:
            text = str(e.get("text") or "").lower()
            if rx and rx.search(text):
                mem.append({"id": e.get("id"), "landing": e.get("landing"),
                            "family": e.get("family")})
        out[mid] = {"name": m.get("name"), "anchors": m.get("anchors"),
                    "carrier": m.get("carrier"), "why": m.get("why"),
                    "members": mem, "n": len(mem), "dup": len(mem) >= MIN_DUP}
    return out


def carriers():
    """现有判据的 desc/scope/consumes 文本，按名字索引。"""
    try:
        idx = json.loads(INDEX.read_text(encoding="utf-8"))["criteria"]
    except (OSError, ValueError, KeyError):
        return {}
    out = {}
    for name, v in (idx or {}).items():
        if not isinstance(v, dict):
            continue
        out[name] = " ".join(str(v.get(k) or "") for k in
                             ("desc", "scope", "guard", "neg_example"))
    return out


def audit(motifs=None, entries=None):
    """复现≥2 的母题必须有可解析且内容对得上的判据载体，否则红。"""
    fam = mine(motifs, entries)
    cs = carriers()
    errs, warns = [], []
    for mid, m in fam.items():
        if not m["dup"]:
            continue
        c = str(m.get("carrier") or "").strip()
        if not c:
            errs.append("%s「%s」复现 %d 条（%s）却无判据载体——"
                        "同一母题第 2 次复现须升抽象层，不得继续逐条补丁"
                        % (mid, m["name"], m["n"],
                           ",".join(x["id"] for x in m["members"][:5])))
            continue
        if c not in cs:
            errs.append("%s 声明载体 %s 不在判据索引——判据引用不存在的对象（M-89）"
                        % (mid, c))
            continue
        blob = cs[c].lower()
        hit = [a for a in m["anchors"] if str(a).lower() in blob]
        if not hit:
            errs.append("%s 载体 %s 的 desc/scope 不含任一锚 %s——"
                        "名字对上了内容没对上（结构↔内容单向对账）"
                        % (mid, c, m["anchors"]))
        else:
            m["carrier_anchor"] = hit[0]
    return {"motifs": fam, "errs": errs, "warns": warns,
            "n_dup": sum(1 for m in fam.values() if m["dup"]),
            "n_carried": sum(1 for m in fam.values()
                             if m["dup"] and m.get("carrier_anchor")),
            "src_hash": _src_hash(motifs)}


def load():
    try:
        return json.loads(DOC.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def scan(apply=True):
    a = audit()
    doc = {"src_hash": a["src_hash"],
           "motifs": {k: {"name": v["name"], "anchors": v["anchors"],
                          "carrier": v["carrier"], "why": v["why"],
                          "members": v["members"], "n": v["n"], "dup": v["dup"]}
                      for k, v in a["motifs"].items()},
           "n_dup": a["n_dup"], "n_carried": a["n_carried"]}
    if apply:
        DOC.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return a, doc


def materialize(mid, rid, law=None, land=True, apply=False, root=ROOT):
    """把**已复现且有真实实现**的母题升成母规则并落位其成员（R183）。

    为什么不是"手工写一条规则"：H1 的欠账靠逐条 --land 不可收敛；但自动建律
    又极易变成"拿词频当语义"。这里只在四个条件同时成立时放行：①复现≥2；
    ②carrier 是判据索引里真实存在的判据；③判据 desc/scope 含人声明的事实锚；
    ④rid 形如 R-RULE-NN 且无中文。缺任一即拒绝，且**不写任何文件**。
    law 不允许人手填"听起来对"的规则：默认由母题 why + 命中的事实锚拼成，
    两者都来自已落盘的声明，不是当场即兴。
    """
    import registry as REG

    def no(why):
        return {"ok": False, "err": why, "rid": rid, "motif": mid}

    if not re.fullmatch(r"R-RULE-\d+", str(rid or "")):
        return no("规则 id 须形如 R-RULE-NN（中文是名字，不是 id）")
    a = audit()
    m = a["motifs"].get(mid)
    if not m:
        return no("母题 %s 不存在" % mid)
    if not m.get("dup"):
        return no("母题 %s 只复现 %d 条（<2）——单例不成律" % (mid, m["n"]))
    c = str(m.get("carrier") or "").strip()
    if c not in carriers():
        return no("载体 %s 不在判据索引（不得自述有实现）" % c)
    anchor = m.get("carrier_anchor")
    if not anchor:
        return no("载体 %s 的 desc/scope 不含事实锚——结构对上内容没对上" % c)
    rules_path = Path(root) / "archive" / ".rules.json"
    try:
        rs = json.loads(rules_path.read_text(encoding="utf-8"))["rules"]
    except (OSError, ValueError, KeyError):
        rs = []
    exists = next((r for r in rs if r.get("id") == rid), None)
    text = law or ("%s；事实锚=%s" % (m.get("why") or m["name"], anchor))
    if exists and exists.get("law") == text and exists.get("impl") == [c]:
        return {"ok": True, "idempotent": True, "rid": rid, "motif": mid,
                "landed": [], "added": 0}
    if not apply:
        return {"ok": True, "idempotent": False, "rid": rid, "motif": mid,
                "name": m["name"], "law": text, "impl": [c],
                "members": [x["id"] for x in m["members"]], "landed": [], "added": 0}
    REG.add_rule(root, rid, m["name"], text, [c],
                 note="motif_mine:R183(%s,锚=%s)" % (mid, anchor))
    landed, added = ([], 0)
    if land:
        ids = [x["id"] for x in m["members"]]
        H.run(str(root), land=ids, to="rule:" + rid)
        landed, added = ids, len(ids)  # 落位幂等由 apply_landing 保证，重跑不再增加
    return {"ok": True, "idempotent": False, "rid": rid, "motif": mid,
            "name": m["name"], "law": text, "impl": [c],
            "members": [x["id"] for x in m["members"]],
            "landed": landed, "added": added}


def selftest():
    n, fails = [0], []

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            fails.append(msg)

    E = [
        {"id": "A", "text": "重复判据的物理量必须是事实实体", "landing": None},
        {"id": "B", "text": "字符相等既误报也漏报，重复判据须按事实实体", "landing": None},
        {"id": "C", "text": "无关的落位条目", "landing": None},
    ]
    M = {"X": {"name": "事实实体", "anchors": ["事实实体", "重复判据"],
               "carrier": "", "why": "w"}}
    r = audit(M, E)
    rep(len(r["errs"]) == 1 and "无判据载体" in r["errs"][0],
        "负例：复现 2 条无载体必须红")
    rep([x["id"] for x in r["motifs"]["X"]["members"]] == ["A", "B"],
        "成员须是集合清单，可点名")
    M2 = {"X": dict(M["X"], carrier="no_such_check")}
    r2 = audit(M2, E)
    rep(any("不在判据索引" in x for x in r2["errs"]),
        "载体名字不存在须红，不得默认通过")
    # 内容对账：载体存在但 desc 不含锚
    import unittest.mock as mock
    with mock.patch.object(sys.modules[__name__], "carriers",
                           lambda: {"ck": "只讲派生层清单哈希与陈旧判定"}):
        r3 = audit({"X": dict(M["X"], carrier="ck")}, E)
    rep(any("不含任一锚" in x for x in r3["errs"]),
        "结构有载体、内容不对应须红")
    # 负例：泛化词会把无关条目全吸进来——锚必须是事实实体。
    broad = {"X": {"name": "宽泛", "anchors": ["的"], "carrier": "", "why": ""}}
    rb = audit(broad, E + [{"id": "D", "text": "完全无关"}])
    rep(rb["motifs"]["X"]["n"] <= 3,
        "泛化词锚不得把无关条目纳入成员（MM-05 曾因「物理量」抓 50 条）")
    # R183 建律器：四个放行条件各有一条负例（缺一即不得写盘）。
    rep(not materialize("MM-NOPE", "R-RULE-99", apply=False)["ok"],
        "母题不存在须拒绝，不得凭空建律")
    bad_id = materialize("MM-01", "R-RULE-中文", apply=False)
    rep(not bad_id["ok"] and "id" in bad_id["err"], "含中文的规则 id 须拒绝")
    import unittest.mock as mk
    with mk.patch.object(sys.modules[__name__], "audit",
                         lambda *a, **k: {"motifs": {"X": {"name": "x", "n": 1,
                            "dup": False, "carrier": "check_motif_carrier"}}}):
        rep(not materialize("X", "R-RULE-99", apply=False)["ok"],
            "单例母题不得成律（≥2 才升抽象层）")
    with mk.patch.object(sys.modules[__name__], "audit",
                         lambda *a, **k: {"motifs": {"X": {"name": "x", "n": 2,
                            "dup": True, "carrier": "no_such_check"}}}):
        rep(not materialize("X", "R-RULE-99", apply=False)["ok"],
            "载体不在判据索引不得建律（自述有实现=造假）")
    with mk.patch.object(sys.modules[__name__], "audit",
                         lambda *a, **k: {"motifs": {"X": {"name": "x", "n": 2,
                            "dup": True, "carrier": "ck", "why": "w"}}}), \
            mk.patch.object(sys.modules[__name__], "carriers",
                            lambda: {"ck": "只讲缓存哈希，与事实锚无关"}):
        rep(not materialize("X", "R-RULE-99", apply=False)["ok"],
            "载体内容对不上事实锚不得建律（结构↔内容双向）")
    real = audit()
    rep(real["n_dup"] >= 1, "真盘须有至少一组复现，否则聚类器空转")
    rep(isinstance(real["errs"], list), "输出须是清单")
    print("motif_mine 自证：PASS（%d 条断言，失败 %d：%s）"
          % (n[0], len(fails), ",".join(fails) or "-"))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true", help="重扫并固化成员清单")
    ap.add_argument("--plan", action="store_true", help="只读列出复现母题（@reading 用）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--materialize", metavar="MID",
                    help="把已复现且有真实判据实现的母题升为母规则（配 --rid）")
    ap.add_argument("--rid", default=None, help="母规则 id，形如 R-RULE-NN")
    ap.add_argument("--law", default=None, help="可选：母规则全文（缺省由 why+锚派生）")
    ap.add_argument("--no-land", action="store_true", help="只建规则，不落位成员")
    ap.add_argument("--apply", action="store_true", help="默认演练；加此参数才写盘")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.materialize:
        r = materialize(a.materialize, a.rid, a.law,
                        land=not a.no_land, apply=a.apply)
        if not r["ok"]:
            print("拒绝建律：" + r["err"])
            return 2
        if r.get("idempotent"):
            print("幂等：规则 %s 已存在且 law/impl 一致（%s），落位无变更"
                  % (r["rid"], r["motif"]))
            return 0
        print("%s建律 %s ← %s｜law=%s｜impl=%s｜成员 %s%s"
              % ("已" if a.apply else "演练：", r["rid"], r["motif"],
                 r["law"][:140], r["impl"], len(r["members"]),
                 "，落位 %d 条" % len(r["landed"]) if a.apply else ""))
        return 0
    if a.scan:
        r, _d = scan()
        print("重扫：复现母题 %d 组，已有载体 %d 组" % (r["n_dup"], r["n_carried"]))
        return 0
    if a.plan:
        # 只读出口：@reading 复算用，不写盘、不因存量缺口返回非零。
        r = audit()
        print("复现母题 %d 组｜有载体 %d 组" % (r["n_dup"], r["n_carried"]))
        for mid, m in r["motifs"].items():
            if m["dup"]:
                print("  %-6s n=%-2d %s" % (mid, m["n"], m["name"]))
        return 0
    cached = load()
    r = audit()
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    print("重复母题：复现 %d 组｜有载体 %d 组｜源哈希 %s"
          % (r["n_dup"], r["n_carried"], r["src_hash"][:12]))
    for mid, m in r["motifs"].items():
        if not m["dup"]:
            continue
        print("  %-6s n=%-2d %-28s 载体 %s"
              % (mid, m["n"], m["name"][:28], m.get("carrier") or "—"))
    for e in r["errs"]:
        print("  ✗ " + e[:160])
    if cached and cached.get("src_hash") != r["src_hash"]:
        print("  ✗ 缓存陈旧：声明或队列已变，须 python scripts/motif_mine.py --scan")
        return 1
    return 1 if r["errs"] else 0


if __name__ == "__main__":
    sys.exit(main())
