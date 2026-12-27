#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产生层回流守卫（reflow guard）——R464 机制③，WARN 级启发式。

## 认知原理

认知须**回流产生层**（判据 check_* / 元门禁脚本 / 协议文档 references/ /
SOP——产生行为的层）才算闭环。「台账记下却未回流」＝「上无认知辨别·未激活」
（死回流：A2 触发≠消费；判例 R-298 性能修复回流产生层）。

growth-ledger 部分条目带 `- reflow_to: ...` 自由文本字段。本模块把
「记下却未回流／回流不可核」的认知 surfaced 出来，供人工复核。

## 诚实边界（不弱判据冒充真值）

- 这是 **WARN 级启发式**，不是真值判据：reflow_to 是自由文本，
  解析不了的一律诚实标 unknown/弱，绝不硬凑「已回流」。
- 分档：无 reflow_to（或缺）→ missing；有文本但零个可解析产物引用 → weak；
  ≥1 个可解析到实存产生层产物 → reflowed（部分解析如实报覆盖率）。
- 解析覆盖率 = 可解析 token 数 / 提取 token 数，逐条与全局都报。
- fail-closed：台账读不到→报错退出不伪造；selftest 全过才 rc=0。
- 记忆解耦（R476 切割 cgmemo·用户裁定接 DSH 标准而非私有插件路径）：本模块不触任何
  外部记忆 store（灵枢/cg/dsh-memory 等记忆插件皆然），不再硬编码任何记忆插件私有路径。
  回流核验只对仓内产生层产物（ledger/references/archive/scripts/contradictions）——
  知识基全仓内自足；mem_ 串不再被当作 cg store token 解析。
- 本模块只读，不改任何既有文件；门禁集成是下一轮的事。

## 消费维（R466 用户补充：有回流≠有消费·束之高阁＝死回流）

回流到实存产物≠回流有效果。R466 reflow-consume 实证：102 去重回流目标＝68 消费
＋34 束之高阁（33.3% 死回流）——死在 references 轮次记录（22）／死端锚点（6）／
族标签（2）／未接线符号（4）；机制核心（crit/scripts/archive/contra）100% 活。
「经活在哪：被读进逻辑里；经死在哪：只被存起来。」自动逐条消费对账**登债**：
naive「目标串见于载体」会被 docstring 叙事/fixture 碰撞/自指误伤，逐 kind 键形态
精细（文档号 vs 模块名 vs 族 id），精确对账需慎设计（精确读数见 R466 reflow-consume）。
边界分诊（boundary_of）＋消费维共构回流健康双维：存在（reflowed/weak/missing→边界）
与效果（consumed/shelf-ware）。

## 产生层产物的可解析形态（尽力而为）

| token 形态 | 解析到 |
|---|---|
| N/M/D/C/R-\\d+ | growth-ledger 实存锚点 |
| check_\\w+ | archive/.criteria-index.json 实存判据 |
| MM-\\d+ | archive/.mechanism-map.json 实存族 |
| references/\\d+ | references/<n>*.md 实存 |
| scripts/\\w+.py | 实存脚本 |
| archive/\\S+ | 实存归档件 |
| X\\d+ | contradictions.md 实存矛盾号 |
| 裸模块名（紧邻 CJK/门禁/# 或实存脚本） | scripts/<名>.py 实存 |

用法：
  python scripts/reflow_guard.py --view       # 真实台账回流总览＋汇总
  python scripts/reflow_guard.py --selftest   # 判别案（内存假数据，不碰真台账）
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

# 引擎资产（判据索引/机制映射/references/scripts）只从引擎根解析（SS/R161：
# 用 root 拼引擎资产在陌生项目必崩）；台账是状态资产，走 ledger_paths 的 root。
try:
    import paths as _P
    ENG = _P.ENGINE_ROOT
except Exception:  # pragma: no cover
    ENG = HERE.parent

# 复用既有路径解析层（勿新造读取系统）；不可用时退回本地候选路径。
try:
    import ledger_paths as _LP
except Exception:  # pragma: no cover
    _LP = None

LEDGER_BOOK = "growth-ledger.md"

# ── 第一性回流边界（对齐 cognitive_bootstrap.EFFECTIVE_ROUND=321）────────────
# R321 起新 M/N 认知命题须回流产生层（cognitive_bootstrap 判红）；R321 前为历史存量
# （reflow_to 字段不回填——回填＝造假·数据 Integrity 约束；但≠存量豁免：历史还在、
# 记录还在，以往实践须深挖·吸收·重构，否则是没人重构的屎山代码——R466 实证 409 条
# 是深挖队列非豁免清单。R-132：凡「修写入点」的改动须同时给一条存量搬运路径）。R/C/D 为记录类
# （缺陷/矛盾/轮次记录·非认知命题·回流字段豁免——一刀切＝把缺陷记录当主张·判据错配）。
# 边界分诊区分修复面（537＝409 历史待挖＋125 记录类＋3 真债）；历史存量走挖掘·吸收·修复非弃置。
REFLOW_REQUIRED_FROM_ROUND = 321
RECORD_KINDS = frozenset({"R", "C", "D"})

# ── 条目解析 ─────────────────────────────────────────────────────────────
# 锚点行（对齐 cognition_topology.GROWTH_RE 的标题形态＋轮次可选，消除解析覆盖缺口）：
#   形态A：**X-nnn（Rnnn·后缀）** / **X-nnn（非R后缀）**——轮次可选
#          （实证漏配：**D-232（补记…）**、**C-314（补正）**）；
#   形态B：**X-nnn**（Rnnn·后缀）——粗体只包 token，轮号在括号外
#          （实证漏配：**N-234**（R246…） 等 6 条）；
#   声明补正/声明更正·前缀对两形态通用；轮次只认 R-前缀，缺省 round=0。
ANCHOR_RE = re.compile(
    r"^(?:[-*][ \t]+)?\*\*(?P<amend>声明补正·|声明更正·)?(?P<kind>[NMDCR])-(?P<num>\d+)"
    r"（(?:R(?P<round>\d+)[^）]*)?[^）]*）\*\*")
ANCHOR_RE_OUT = re.compile(
    r"^(?:[-*][ \t]+)?\*\*(?P<amend>声明补正·|声明更正·)?(?P<kind>[NMDCR])-(?P<num>\d+)\*\*"
    r"（(?:R(?P<round>\d+)[^）]*)?[^）]*）")
REFLOW_RE = re.compile(r"^\s*[-*]?\s*\**\s*reflow_to\s*[：:]\s*(?P<val>.+?)\**\s*$")


def parse_entries(text):
    """把台账文本切成认知条目。返回 [{anchor,kind,num,round,amend,body,reflow}]。

    声明补正/声明更正·X-nnn 不另立条目，其 body（含 reflow_to）并入
    同号主条目（补正常在后，主条目可能尚不存在——则先立壳待并）。
    """
    entries = {}   # anchor -> dict
    order = []
    cur = None
    cur_amend = False
    for line in text.splitlines():
        m = ANCHOR_RE.match(line)
        if m is None:
            m = ANCHOR_RE_OUT.match(line)   # 形态B：粗体只包 token，轮号在括号外
        if m:
            anchor = "%s-%s" % (m.group("kind"), m.group("num"))
            rnd = m.group("round")   # 轮次可选形态：round=None → 0
            if m.group("amend"):
                # 修正条目：并入主条目（不另计数）
                base = entries.get(anchor)
                if base is None:
                    base = {"anchor": anchor, "kind": m.group("kind"),
                            "num": int(m.group("num")),
                            "round": int(rnd) if rnd else 0,
                            "body": [], "reflow": None, "amended": True}
                    entries[anchor] = base
                    order.append(anchor)
                base["body"].extend(line.split("**", 1)[-1:])
                # 补正正文可能整行就是字段，收进 body 供 reflow 扫描
                base["body"].append(line)
                cur = base
                cur_amend = True
                continue
            cur = {"anchor": anchor, "kind": m.group("kind"),
                   "num": int(m.group("num")), "round": int(rnd) if rnd else 0,
                   "body": [line], "reflow": None, "amended": False}
            entries[anchor] = cur
            order.append(anchor)
            cur_amend = False
            continue
        if line.startswith("## "):
            cur = None
            continue
        if cur is not None:
            cur["body"].append(line)
            rm = REFLOW_RE.match(line)
            if rm:
                # 声明补正的 reflow_to 是更正声明：按更正语义覆盖主条目原 reflow
                # （非实例修复——补正本该生效；原「首条先占」使 weak 散文 reflow 挡住补正落点）
                if cur_amend:
                    cur["reflow"] = rm.group("val").strip()
                elif cur["reflow"] is None:
                    cur["reflow"] = rm.group("val").strip()
    # 合并后统一提取 reflow（补正字段在 body 里）
    for a in order:
        e = entries[a]
        if e["reflow"] is None:
            for ln in e["body"]:
                rm = REFLOW_RE.match(ln)
                if rm:
                    e["reflow"] = rm.group("val").strip()
                    break
    return [entries[a] for a in order]


def load_ledger_text(root):
    """经 ledger_paths 解析台账路径（唯一配置源），失败 fail-closed。"""
    p = None
    if _LP is not None:
        try:
            p = _LP.resolve(str(root), LEDGER_BOOK)
        except Exception:
            p = None
    if p is None or not Path(p).exists():
        for cand in (Path(root) / "archive" / "governance" / LEDGER_BOOK,
                     Path(root) / "references" / LEDGER_BOOK):
            if cand.exists():
                p = cand
                break
    if p is None or not Path(p).exists():
        raise IOError("growth-ledger 台账不可读（fail-closed）：%s" % root)
    return io.open(str(p), encoding="utf-8").read(), Path(p)


# ── reflow_to 自由文本 → token 提取 ─────────────────────────────────────
# 注意：Python3 的 \b 把 CJK 也算 \w，「D-215四要素」会在数字与汉字间失去
# 词边界。故一律用 ASCII 词符 lookaround，不让汉字干扰边界判定。
_AHEAD = r"(?![A-Za-z0-9_-])"
_BEHIND = r"(?<![A-Za-z0-9_-])"
TOK_PATTERNS = [
    ("anchor", re.compile(_BEHIND + r"([NMDCR]-\d+)" + _AHEAD)),
    ("crit",   re.compile(_BEHIND + r"(check_[A-Za-z0-9_]+)" + _AHEAD)),
    ("family", re.compile(_BEHIND + r"(MM-\d+)" + _AHEAD)),
    ("ref",    re.compile(r"\breferences/(\d+)")),
    ("script", re.compile(r"\bscripts/([A-Za-z0-9_.-]+\.py)\b")),
    ("arch",   re.compile(r"\barchive/([A-Za-z0-9_.-]+)")),
    ("contra", re.compile(_BEHIND + r"X(\d+)" + _AHEAD)),
    ("filehash", re.compile(r"\b([A-Za-z0-9_.-]+\.py)#([A-Za-z0-9_]+)")),
]
# 裸模块名候选：小写标识符，且（紧邻 CJK ／ 后随 门禁·元门禁·# ／ 实存脚本）
BARE_RE = re.compile(r"(?<![\w-])([a-z][a-z0-9_]{2,})(?![\w-])")


# ── 记忆解耦（R476）：cgmemo/cg store 解析已切割 ────────────────────────────
# 本模块不触任何外部记忆 store（灵枢/cg/dsh-memory 等记忆插件皆然）。回流核验只对
# 仓内产生层产物。mem_ 串不再被当作 cg store token（切掉对记忆插件的私有路径依赖）。


def extract_tokens(reflow_text):
    """从 reflow_to 自由文本提取可识别的产物引用 token。

    返回 [(token, kind)]。散文限定词（四要素/回流/元门禁等）不是 token，
    不计入分母——覆盖率只对「可识别的产物引用」负责，诚实不硬凑。
    """
    if not reflow_text:
        return []
    spans = []   # (start, end) 已被吃掉的范围，避免重复计数
    toks = []

    def _covered(s, e):
        return any(not (e <= cs or s >= ce) for cs, ce in spans)

    for kind, pat in TOK_PATTERNS:
        for m in pat.finditer(reflow_text):
            if kind == "filehash":
                tok = m.group(1) + "#" + m.group(2)
            else:
                tok = m.group(0)
            if _covered(m.start(), m.end()):
                continue
            spans.append((m.start(), m.end()))
            toks.append((tok, kind))
    # 裸模块名：仅当紧邻 CJK（如 perf_dimension元门禁 / decision_closure待决册）
    # 或后随 元门禁/门禁/# 时视为引用；否则是散文，不计。
    for m in BARE_RE.finditer(reflow_text):
        if _covered(m.start(1), m.end(1)):
            continue
        after = reflow_text[m.end(1):]
        nxt_cjk = bool(after) and "\u4e00" <= after[0] <= "\u9fff"
        gate_kw = re.match(r"\s*(?:元门禁|门禁|#|待决册|SOP|机制)", after)
        if nxt_cjk or gate_kw:
            spans.append((m.start(1), m.end(1)))
            toks.append((m.group(1), "bare"))
    return toks


# ── 解析上下文（产生层产物实存性） ─────────────────────────────────────
class ReflowContext:
    def __init__(self, root, ledger_text, eng=None):
        # root＝状态根（台账/矛盾登记所在）；eng＝引擎根（判据索引等引擎资产）。
        # 引擎资产一律从 eng（缺省 ENG=paths.ENGINE_ROOT）解析，不用 root 拼（SS）。
        self.root = Path(root)
        self.eng = Path(eng) if eng is not None else ENG
        self.anchors = set()
        for m in re.finditer(r"\*\*(?:声明补正·|声明更正·)?([NMDCR])-(\d+)（R\d+",
                             ledger_text or ""):
            self.anchors.add("%s-%s" % (m.group(1), m.group(2)))
        self.crit = self._load_json_keys(
            self.eng / "archive" / ".criteria-index.json", ("criteria",))
        self.mech_text = self._read(self.eng / "archive" / ".mechanism-map.json")
        self.refs_dir = self.eng / "references"
        self.scripts_dir = self.eng / "scripts"
        self.contra_text = self._read(
            self.root / "archive" / "governance" / "contradictions.md")
        # 修正条目引用的锚点也视为实存（补正指向主条目）
        self.anchors.update(
            "%s-%s" % (e_kind, e_num)
            for e_kind, e_num in re.findall(
                r"声明(?:补正|更正)·([NMDCR])-(\d+)", ledger_text or ""))

        # 记忆解耦（R476）：cgmemo store 解析已切割——本模块不触外部记忆 store。

    @staticmethod
    def _read(p):
        try:
            return io.open(str(p), encoding="utf-8").read()
        except OSError:
            return ""

    @staticmethod
    def _load_json_keys(p, path):
        try:
            d = json.load(io.open(str(p), encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
            if d is None:
                return set()
        return set(d.keys()) if isinstance(d, dict) else set()

    def resolve(self, tok, kind):
        """True=可解析到实存产生层产物；False=引用了但不可核。"""
        try:
            if kind == "anchor":
                return tok in self.anchors
            if kind == "crit":
                return tok in self.crit
            if kind == "family":
                return tok in self.mech_text
            if kind == "ref":
                if not self.refs_dir.exists():
                    return False
                n = tok.split("/", 1)[1]
                return any(p.name.split("-", 1)[0] == n for p in self.refs_dir.glob("*.md"))
            if kind == "script":
                return (self.scripts_dir / tok.split("/", 1)[1]).exists()
            if kind == "arch":
                name = tok.split("/", 1)[1]
                # 归档件两可（引擎收据/状态派生件都有）：任一根实存即可核
                return ((self.eng / "archive" / name).exists()
                        or (self.root / "archive" / name).exists())
            if kind == "contra":
                # tok 为全匹配「X30」，直接在矛盾登记原文里核在场
                return tok in self.contra_text
            if kind == "filehash":
                script, _, fn = tok.partition("#")
                if not (self.scripts_dir / script).exists():
                    return False
                if fn in self.crit:
                    return True
                src = self._read(self.scripts_dir / script)
                # 标识符在场即可（def/常量/赋值都算引用到实存符号），
                # ASCII lookaround 防 CJK 粘连误判。
                return re.search(_BEHIND + re.escape(fn) + _AHEAD, src) is not None
            if kind == "bare":
                return (self.scripts_dir / ("%s.py" % tok)).exists()
        except Exception:
            return False
        return False

# ── 分档 ─────────────────────────────────────────────────────────────────
STATUS_LABEL = {"reflowed": "已回流", "weak": "回流弱/不可核", "missing": "缺回流记录"}


def boundary_of(r):
    """missing 条目的边界分诊（第一性回流边界·对齐 cognitive_bootstrap）。非 missing 返 None。
    三向：round < REFLOW_REQUIRED_FROM_ROUND → "legacy"（历史存量·reflow_to 不回填
    [Integrity] 但≠豁免——须深挖·吸收·重构·深挖队列）；kind ∈ R/C/D → "record-exempt"（记录类·回流字段豁免·记录非命题）；kind ∈ M/N（约定后）→
    "true-debt"（真债·新命题须回流·可行动修复面）。"""
    if r.get("status") != "missing":
        return None
    if r.get("round", 0) < REFLOW_REQUIRED_FROM_ROUND:
        return "legacy"
    if r.get("kind") in RECORD_KINDS:
        return "record-exempt"
    return "true-debt"


def classify(entry, ctx):
    """返回 {status, tokens:[(tok,kind,resolved)], resolved, total}。"""
    reflow = entry.get("reflow")
    if not reflow:
        return {"status": "missing", "tokens": [], "resolved": 0, "total": 0}
    toks = extract_tokens(reflow)
    resolved = sum(1 for t, k in toks if ctx.resolve(t, k))
    if not toks:
        status = "weak"      # 有文本但一个产物引用都提不出/核不了
    elif resolved == 0:
        status = "weak"      # 引用了但全部不可核——诚实标弱，不硬判
    else:
        status = "reflowed"  # ≥1 可解析到实存产生层产物
    out = {"status": status,
           "tokens": [(t, k, ctx.resolve(t, k)) for t, k in toks],
           "resolved": resolved, "total": len(toks)}
    return out


def scan(root):
    text, path = load_ledger_text(root)
    ctx = ReflowContext(root, text)
    entries = parse_entries(text)
    results = []
    for e in entries:
        r = classify(e, ctx)
        r["anchor"] = e["anchor"]
        r["kind"] = e["kind"]
        r["round"] = e["round"]
        r["reflow"] = e.get("reflow")
        results.append(r)
    return results, path


def summarize(results):
    n = len(results)
    ref = [r for r in results if r["status"] == "reflowed"]
    weak = [r for r in results if r["status"] == "weak"]
    miss = [r for r in results if r["status"] == "missing"]
    tot = sum(r["total"] for r in results)
    res = sum(r["resolved"] for r in results)
    cov = (100.0 * res / tot) if tot else 0.0
    # 边界分诊：missing 中区分历史待挖/记录类豁免/真债（真债＝可行动回流修复面，止 400+
    # 存量条目淹没少数真债——reflow-audit R466 实证 537＝409＋125＋3）。
    b_legacy = sum(1 for r in miss if boundary_of(r) == "legacy")
    b_record = sum(1 for r in miss if boundary_of(r) == "record-exempt")
    b_debt = [r["anchor"] for r in miss if boundary_of(r) == "true-debt"]
    return {"total": n, "reflowed": len(ref), "weak": len(weak),
            "missing": len(miss), "tokens": tot, "resolved": res,
            "coverage": cov,
            "missing_legacy": b_legacy, "missing_record_exempt": b_record,
            "missing_true_debt": len(b_debt), "true_debt_anchors": b_debt}


# ── 输出 ─────────────────────────────────────────────────────────────────
def print_view(results, path):
    s = summarize(results)
    print("回流总览（%s）" % path)
    print("=" * 72)
    for r in results:
        mark = {"reflowed": "OK ", "weak": "WARN", "missing": "WARN"}[r["status"]]
        line = "[%s] %-9s (R%-4d) %s" % (
            mark, r["anchor"], r["round"], STATUS_LABEL[r["status"]])
        if r["total"]:
            line += "  解析 %d/%d" % (r["resolved"], r["total"])
            unresolved = [t for t, k, ok in r["tokens"] if not ok]
            if unresolved:
                line += "  不可核: " + ", ".join(unresolved[:4])
        elif r["reflow"]:
            line += "  reflow_to 无可识别产物引用: %s" % r["reflow"][:40]
        if r.get("note"):
            line += "  注记: %s" % r["note"]
        print(line)
    print("=" * 72)
    print("汇总：认知条目 %d ｜ 已回流 %d ｜ 缺回流记录 %d ｜ 回流弱/不可核 %d"
          % (s["total"], s["reflowed"], s["missing"], s["weak"]))
    print("解析覆盖率：%d/%d token = %.1f%%（reflow_to 为自由文本，"
          "未解析部分诚实标 unknown，不硬判）"
          % (s["resolved"], s["tokens"], s["coverage"]))
    print("缺回流记录 %d 边界分诊＝历史存量（待深挖吸收·非豁免）%d ＋ 记录类豁免 %d ＋ 真债 %d"
          % (s["missing"], s["missing_legacy"], s["missing_record_exempt"],
             s["missing_true_debt"]))
    if s["true_debt_anchors"]:
        print("真债（约定后 M/N 缺回流·可行动修复面）：%s"
              % ", ".join(s["true_debt_anchors"][:12]))


# ── selftest（内存假数据＋临时目录假产物，不碰真实台账） ────────────────
def selftest():
    fails = []
    ncase = [0]

    def check(name, cond):
        ncase[0] += 1
        print("  %s %s" % ("PASS" if cond else "FAIL", name))
        if not cond:
            fails.append(name)

    tmp = tempfile.mkdtemp(prefix="reflow-guard-selftest-")
    fake = Path(tmp)
    (fake / "scripts").mkdir()
    (fake / "references").mkdir()
    (fake / "archive").mkdir()
    (fake / "archive" / "governance").mkdir()
    (fake / "scripts" / "fake_mod.py").write_text("# fake\n", encoding="utf-8")
    (fake / "references" / "98-fake.md").write_text("# fake\n", encoding="utf-8")
    io.open(str(fake / "archive" / ".criteria-index.json"), "w",
           encoding="utf-8").write(json.dumps(
               {"criteria": {"check_fake_known": {}}}, ensure_ascii=False))
    io.open(str(fake / "archive" / ".mechanism-map.json"), "w",
           encoding="utf-8").write(json.dumps({"MM-77": {}}, ensure_ascii=False))
    (fake / "archive" / "governance" / "contradictions.md").write_text(
        "X12 某矛盾\n", encoding="utf-8")

    fake_ledger = "\n".join([
        "## R900 测试",
        "**N-900（R900）**：条目一",
        "- reflow_to: scripts/fake_mod.py + check_fake_known",
        "",
        "**M-900（R900）**：条目二（无回流字段）",
        "",
        "**D-900（R900）**：条目三",
        "- reflow_to: scripts/ghost_mod.py + check_ghost",
        "",
        "**C-900（R900）**：条目四",
        "- reflow_to: scripts/fake_mod.py + check_ghost + references/98 + MM-77 + X99",
        "",
        "**声明补正·N-901（R900）**：补正",
        "- reflow_to: references/98",
        "",
    ])
    ctx = ReflowContext(fake, fake_ledger, eng=fake)
    entries = parse_entries(fake_ledger)
    res = {}
    for e in entries:
        c = classify(e, ctx)
        c["anchor"] = e["anchor"]
        c["kind"] = e["kind"]
        c["round"] = e["round"]
        res[e["anchor"]] = c

    # ① 有 reflow 且可解析 → 通过
    check("① 可解析→reflowed", res["N-900"]["status"] == "reflowed")
    check("① 补正并入主条目(N-901)", res["N-901"]["status"] == "reflowed"
          and res["N-901"]["resolved"] == 1)
    # ② 无 reflow → WARN 缺失
    check("② 无reflow→missing", res["M-900"]["status"] == "missing")
    # ③ 有 reflow 但目标不存在 → WARN 弱
    check("③ 目标不存在→weak", res["D-900"]["status"] == "weak"
          and res["D-900"]["resolved"] == 0)
    # ④ 解析覆盖率计算正确：C-900 五 token（script/crit/ref/MM/contra）
    #    可解析 = fake_mod.py + references/98 + MM-77 = 3；check_ghost/X99 不可核
    c = res["C-900"]
    check("④ 覆盖率分子分母(3/5)", c["total"] == 5 and c["resolved"] == 3)
    all_tot = sum(r["total"] for r in res.values())
    all_res = sum(r["resolved"] for r in res.values())
    # 全局：N-900 2/2 + C-900 3/5 + N-901 1/1 + D-900 0/2 = 6/10
    check("④ 全局覆盖率 6/10 (got %d/%d)" % (all_res, all_tot),
          all_res == 6 and all_tot == 10)
    # 汇总函数一致性
    s = summarize(list(res.values()))
    check("汇总计数一致", s["reflowed"] == 3 and s["missing"] == 1
          and s["weak"] == 1 and abs(s["coverage"] - 60.0) < 1e-9)

    # ⑤ 边界分诊（第一性回流边界）：历史待挖/记录类豁免/真债三向
    b_lines = [
        "**N-100（R100）**：存量条目（约定前·无回流）",
        "",
        "**R-77（R900）**：记录类条目（轮次记录·无回流）",
        "",
        "**M-88（R900）**：约定后新命题（无回流）",
        "",
    ]
    b_ledger = chr(10).join(b_lines)
    b_ctx = ReflowContext(fake, b_ledger, eng=fake)
    b_res = {}
    for e in parse_entries(b_ledger):
        c = classify(e, b_ctx)
        c["anchor"] = e["anchor"]
        c["kind"] = e["kind"]
        c["round"] = e["round"]
        b_res[e["anchor"]] = c
    check("⑤ 边界-历史存量（R100<321→legacy·待深挖非豁免）",
          boundary_of(b_res["N-100"]) == "legacy")
    check("⑤ 边界-记录豁免（R 类→record-exempt）",
          boundary_of(b_res["R-77"]) == "record-exempt")
    check("⑤ 边界-真债（M 约定后→true-debt）",
          boundary_of(b_res["M-88"]) == "true-debt")
    bs = summarize(list(b_res.values()))
    check("⑤ 边界计数（1/1/1＋锚点）", bs["missing_legacy"] == 1
          and bs["missing_record_exempt"] == 1 and bs["missing_true_debt"] == 1
          and bs["true_debt_anchors"] == ["M-88"])

    # ⑥ 记忆解耦（R476 切割 cgmemo）：mem_ 串不再被当作 cg store token
    #    （知识基仓内自足·回流核验只对仓内产生层产物·接 DSH 标准 MCP/skill）。
    toks_d = extract_tokens("cg contextual 节点 mem_1798040984497_c0ffe5（CCG 六要素）")
    check("⑥ 解耦：mem_ 串不产生 cgmemo token",
          all(k != "cgmemo" for _, k in toks_d))

    # ⑦ F1 回归（列表前缀形态）：早期 529 条列表形态真实条目曾漏在严式锚点分母外，
    #    致真吸收率分母偏小、率虚高。本案钉死解析器不得再悄悄漏列表形态条目。
    #    形态B：- **X-nnn**（Rnnn）：…；形态A：- **X-nnn（Rnnn）**：…
    l_lines = [
        "## R900 列表形态回归",
        "- **N-902**（R900）：列表形态B条目",
        "- reflow_to: scripts/fake_mod.py",
        "",
        "- **N-903（R900）**：列表形态A条目",
        "",
    ]
    l_ledger = chr(10).join(l_lines)
    l_anchors = [e["anchor"] for e in parse_entries(l_ledger)]
    check("⑦ F1回归-列表形态B入解析（- **N-902**（R900））", "N-902" in l_anchors)
    check("⑦ F1回归-列表形态A入解析（- **N-903（R900）**）", "N-903" in l_anchors)

    print("selftest: %s（%d 案）" % ("ALL PASS" if not fails else "FAIL",
                                     ncase[0]))
    return 0 if not fails else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="产生层回流守卫（WARN 级启发式）")
    ap.add_argument("--root", default=str(HERE.parent),
                    help="项目根（缺省＝本脚本上级目录）")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--view", action="store_true", help="回流总览＋汇总")
    g.add_argument("--selftest", action="store_true", help="判别案（假数据）")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    try:
        results, path = scan(a.root)
    except Exception as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1   # fail-closed：读不到台账不伪造读数
    print_view(results, path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
