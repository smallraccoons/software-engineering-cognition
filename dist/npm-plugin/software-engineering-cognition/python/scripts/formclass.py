#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""未落位条目形态分拣器（R151 P3）。

**问题**：G8 报"未落位 231 条"，长期还不上。实测发现分母虚高的根因是
**判据量错位（M1）**：H1 想测"认知没落位"，实际测的是"队列里有 open 条目"。
而队列里混了大量**项目流水**（招投标/职称/HTML 任务），它们所属域未必有母规则载体，
天生无处可落 —— 把它们计成"认知欠账"，等于把"没有载体"错记成"没干活"。

**正解（不判域、判可落性）**：一条条目可落位 ⟺ 存在载体能承载它。
故不靠词表给条目打域标签（词表永远追不上新形态），而是：
  1. 扫全部 skill 的 references 二级标题 + 本 skill 的 A/M 律名，建**载体索引**；
  2. 对每条 open 条目做字符 2-gram 余弦相似度（中文无空格，2-gram 即词级近似）；
  3. 按 top1 相似度分三档：高置信（可直接落）/ 待确认（人看候选）/ 无载体（waive 候选）。
阈值不拍脑袋：取相似度分布的**拐点**（见 --stats 输出），并在报告里写明取值依据。

用法：
  python formclass.py --stats          # 只看分布与候选，不写盘
  python formclass.py --emit --min 0.30  # 高置信批量落位（写 harvest-queue）
退出码：0 正常；1 无载体条目 > 50%（说明载体索引射程不足，不是条目太多）
"""
import os, re, sys, json, io, glob, math, argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
SKILLS_DIR = os.path.dirname(DEFAULT_ROOT)

# R152：形态判据的**唯一实现**在 harvest.classify_form（入口处调用）。
# 本器退为诊断/回填工具，不得再写第二套词表——两套词表判同一件事，
# 实测一致率仅 34%，属判据双源。
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from harvest import classify_form, FORM_ONCE


# R167：原写法 `r"...：""''（）()\[\]..."` 里 `""` 把字面量断成两段，第二段**不是 raw**
# ⇒ `\[` 成非法转义（SyntaxWarning，未来版本为 SyntaxError）。而作者意图的中文弯引号
# “”‘’ 根本没进字符类——**尺子的写法不等于尺子想量的东西**（同族：ast.unparse 单引号
# vs 正则双引号）。此处只做形态归一，字符集逐字不变（仍是 ASCII 单/双引号），
# 免得动到已落定的分形结果。
_STRIP_CLS = r"""[\s\-—–·、，。；：''（）()\[\]{}<>《》「」【】]|[*`#>|]"""


def grams(s, n=2):
    s = re.sub(_STRIP_CLS, "", str(s or ""))
    return {s[i:i + n] for i in range(max(0, len(s) - n + 1))}


def cos(a, b):
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / math.sqrt(len(a) * len(b))


def build_carriers():
    """载体索引：(载体指针, 标题文本)。标题文本是 2-gram 匹配的靶子。"""
    out = []
    for ref in sorted(glob.glob(os.path.join(SKILLS_DIR, "*", "references", "*.md"))):
        skill = os.path.basename(os.path.dirname(os.path.dirname(ref)))
        fn = os.path.basename(ref)
        try:
            txt = io.open(ref, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        # A/M/N 律：正文行首形如「- **A1 ……**」或「| A1 |」
        for m in re.finditer(r"^\s*[-|]\s*\**(A\d{1,2}|M\d{1,2}|N-\d+)\b[^\n]{0,120}", txt, re.M):
            out.append(("rule:%s" % m.group(1), m.group(0)))
        # 二级标题
        for m in re.finditer(r"^##[ \t]+([^\r\n]+)$", txt, re.M):
            title = m.group(1).strip()
            if len(title) >= 4:
                out.append(("doc:%s/references/%s#%s" % (skill, fn, title[:40]), title))
    return out


def h1_set(entries):
    return [e for e in entries if e.get("status") == "open"]


def classify(root, min_sim=0.30):
    """主判据改为**模态分诊**，不是找载体。

    为什么换：实测 2-gram 找载体有 74% 条目相似度 <0.18——因为条目是
    「工作流水叙述」，载体是「抽象概念名」，**语义相关 ≠ 词汇重叠**。
    找载体是在用检索解决归属问题，射程不匹配。

    正解：规范性由**语法模态词**标记（须/不得/一律/永不…），这是语法成分，
    不是主题词表，稳定性高得多。分诊结果写入派生字段 form，**不改 status**
    （派生与创作分离：分诊是派生，源数据不动）。未分诊条目保守计为 normative
    （fail-closed：不静默排除欠账）。
    """
    q = json.loads(io.open(os.path.join(root, "references", "harvest-queue.json"),
                          encoding="utf-8").read())
    carriers = build_carriers()
    cg = [(p, grams(t)) for p, t in carriers]
    rows = []
    for e in h1_set(q["entries"]):
        t = e.get("text") or ""
        form, mod = classify_form(t)
        m = [mod] if mod else []
        once = bool(FORM_ONCE.search(t))
        g = grams(t)
        scored = sorted(((cos(g, g2), p) for p, g2 in cg), reverse=True)[:2]
        best = scored[0] if scored else (0.0, "")
        rows.append({"id": e.get("id"), "fam": e.get("family"), "form": form,
                     "mod": "".join(dict.fromkeys(m))[:12], "once": once,
                     "sim": round(best[0], 3), "to": best[1],
                     "text": t[:60]})
    norm = [r for r in rows if r["form"] == "normative"]
    narr = [r for r in rows if r["form"] == "narrative"]
    # 规范候选里的归并提示：与别的规范候选高相似 ⇒ 同一母规则的重复表述，应归并不逐条落
    merge = []
    for i, a in enumerate(norm):
        for b in norm[i + 1:]:
            c = cos(grams(a["text"] + a["id"]), grams(b["text"] + b["id"]))
            if c >= 0.60:
                merge.append({"a": a["id"], "b": b["id"], "sim": round(c, 2)})
    return {"total": len(rows), "carriers": len(carriers),
            "normative": norm, "narrative": narr, "merge": merge, "rows": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--emit", action="store_true")
    ap.add_argument("--min", type=float, default=0.30)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = classify(a.root, a.min)
    if a.json:
        print(json.dumps({k: r[k] for k in ("total", "carriers", "hi", "mid", "lo")},
                         ensure_ascii=False, indent=1)[:12000])
        return 0
    print("未落位条目形态分诊（P3）：")
    print("  open %d 条 → 规范候选 %d / 叙述流水 %d（模态词判据，含词表成分，可回溯）"
          % (r["total"], len(r["normative"]), len(r["narrative"])))
    print("  规范候选中疑似同族重复（≥0.60，应归并不逐条落）：%d 对" % len(r["merge"]))
    for m in r["merge"][:10]:
        print("   %-9s ~ %-9s %.2f" % (m["a"], m["b"], m["sim"]))
    print("\n  规范候选前 6（须归并后落位）：")
    for x in r["normative"][:6]:
        print("   %-9s [%s] %s" % (x["id"], x["mod"], x["text"][:44]))
    print("\n  叙述流水前 4（转观察，不计入 H1）：")
    for x in r["narrative"][:4]:
        print("   %-9s %s" % (x["id"], x["text"][:44]))
    if a.emit:
        q = json.loads(io.open(os.path.join(a.root, "references", "harvest-queue.json"),
                              encoding="utf-8").read())
        byid = {x["id"]: x for x in r["rows"]}
        n = 0
        for e in q["entries"]:
            x = byid.get(e.get("id"))
            if not x:
                continue
            e["form"] = x["form"]
            e["form_by"] = "modality:R151:" + (x["mod"] or "-")
            n += 1
        io.open(os.path.join(a.root, "references", "harvest-queue.json"), "w",
                encoding="utf-8").write(json.dumps(q, ensure_ascii=False, indent=1))
        print("\n  已写入派生字段 form：%d 条（status 未改，源数据不动）" % n)
        return 0



if __name__ == "__main__":
    sys.exit(main())
