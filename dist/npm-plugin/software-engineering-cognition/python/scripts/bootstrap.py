#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bootstrap · 状态根初始化（R161）。

## 为什么需要

R161 实测：引擎复制到空目录、`--target` 指向陌生项目，gate 不再崩溃，但立刻
fail-closed 阻断于「audit-log.md：无法读取文件」——**把「这个项目还没开始用
认知插件」判成了「台账损坏」**。

这是"三态不可区分"的老缺陷在新场景复现：判据的输入有三种状态
  ① 已初始化且完好 → 正常判
  ② 从未初始化      → 不是缺陷，是首次运行
  ③ 已初始化但台账缺 → 真缺陷（台账被删/被搬走）
原实现把 ②③ 压成同一个 env_error，于是陌生人第一次跑就吃到 exit 2，
而退出码不区分 ②③，他也无从知道该做什么。

## 区分依据

唯一可机判的物理量是**初始化标记**：`.cognition-init.json` 存在 ⟺ 曾初始化过。
  · 无标记 且 无 archive/  → ②（提示 bootstrap，不算缺陷）
  · 有标记 但 台账缺      → ③（判红，fail-closed）
  · 无标记 但 有 archive/  → 历史副本（R161 前建的仓），按已初始化处理并
                             可 `--stamp-legacy` 补标记——不能因为没标记就把
                             老仓的台账判成"损坏"

## 为什么幂等

bootstrap 会被反复调用（每次换机器/每次 CI 干净检出）。已存在的文件一律不覆盖：
覆盖 = 用模板抹掉真实台账，那是本插件最不能犯的错（append-only 的前提）。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

INIT_MARK = ".cognition-init.json"
# R164：账本集合只有一处声明源（ledger_paths.LEDGERS）。本文件原先自持一份 3 本
# 元组，与 lp 形成双源：R164 把 contradictions.md / cases.md 纳入账本类后，
# bootstrap 仍在建"旧的三本"，新装的包首接就缺两本——双源漂移的即时后果。
import ledger_paths as _lp  # noqa: E402
GOV = _lp.LEDGERS

# 台账骨架：只给表头，不伪造任何记录。伪造首条记录 = 让"有台账"冒充"有实践"。
_SKELETON = {
    # R163：骨架只给 schema，不伪造记录（伪造首条 = 让"有台账"冒充"有实践"）。
    # 原骨架只有表头，而门禁契约要求 append-only 声明 / MANUAL 标注纪律 /
    # 被动文档诚实标注 /「何时可重新考虑」/ 不自评满格 / 五类定义 / 自动回流边界。
    # 这些是**格式**（任何同类台账都该有），不是"本项目写了什么"：
    # 缺格式＝装配缺陷（该判红）；缺条目＝还没长成（观察项）。
    # 两者混判的结果是新装插件必然全红，用户从中学到的是"忽略门禁"。
    "audit-log.md": "# 审计台账（append-only）\n\n"
                    "> 由 bootstrap 建立；本文件只可追加，不可改写既有行。\n"
                    "> 本文件是**被动文档**：不能自主触发审计，须由轮次收尾驱动。\n"
                    "> 人工判定项标 `MANUAL / 待人工确认`，不得由脚本代填或代签。\n"
                    "> 每条否决须写「何时可重新考虑」；自评不自评满格。\n\n"
                    "| 轮次 | 日期 | 结论 | 证据 |\n|---|---|---|---|\n",
    "joint-reviews.md": "# 联合评审台账（append-only）\n\n"
                        "| 轮次 | 日期 | 裁定人 | 裁定 | 依据 |\n|---|---|---|---|---|\n",
    "growth-ledger.md": "# 生长台账（append-only）\n\n"
                        "## 五类定义\n\n"
                        "- **N 新增**：新的判据 / 机制 / 载体\n"
                        "- **M 归并**：两个以上同类合并为一\n"
                        "- **D 消融**：判定被证伪而撤销\n"
                        "- **C 修正**：既有判定的口径纠正\n"
                        "- **R 失败回流**：缺陷回流到产生层并复验\n\n"
                        "## 自动回流边界\n\n"
                        "- 自动的部分：机械检出（脚本能判的形态）\n"
                        "- 不自动的部分：裁定、取舍、优先级\n"
                        "- 不自计时：回流不产生时间压力，逾期由挂账期限单独管\n\n"
                        "## 登记\n\n"
                        "| 轮次 | 日期 | 下沉量 | 入口量 | 守恒式 |\n|---|---|---|---|---|\n\n"
                        "### N 新增\n\n### M 归并\n\n### D 消融\n\n"
                        "### C 修正\n\n### R 失败回流\n\n> schema：每条回流须写明**产生层落点**（缺陷在哪个层产生）与**复验证据**（修完用什么复判）。harvest 与 gate 都按这两个词定位字段。\n",
    # R164：账本类补齐两本（contradictions / cases）。骨架只给**格式**：
    # 要素清单与表头在，条目空着。理由同 growth-ledger——把作者踩过的 14 个矛盾
    # 当所有人的门槛，就是 R163 已判过的"要求新用户补写我的历史"（P3 伪缺陷）。
    "contradictions.md": "# 矛盾登记（append-only）\n\n"
                        "> 规则：新矛盾只可追加，不复写历史。每条必须含：编号、双方原文（文件:行号）、"
                        "归属、归因、消融裁定、落点守卫、复判触发。\n"
                        "> 归因限四类：**域混用 / 口径漂移 / 状态轴错位 / 指针断链**；"
                        "越出枚举须另立 `Xn-E` 补正条目。\n"
                        "> 本文件只给格式；条目由项目自己在实战中长出。"
                        "**没有记录 ≠ 没有矛盾**，只是尚未登记（观察项，不是通过）。\n\n"
                        "| 编号 | 双方原文 | 归属 | 归因 | 消融裁定 | 落点守卫 | 复判触发 |\n"
                        "|---|---|---|---|---|---|---|\n",
    "cases.md": "# 可回放案例（append-only）\n\n"
                "> 每个案例按五要素写：症状 / 产生层 / 缺失判据 / 回流动作 / 验证。\n"
                "> 只给格式，不伪造案例：**案例是证据，不是定义**——空案例库不影响判据成立，"
                "但一条案例都没有时不得声称「案例已覆盖」。\n\n"
                "| 编号 | 症状 | 产生层 | 缺失判据 | 回流动作 | 验证 |\n"
                "|---|---|---|---|---|---|\n",
}


def init(state_root, with_criteria=True) -> dict:
    """在 state_root 建最小骨架。返回 {created, skipped, mark}。"""
    root = Path(state_root)
    created, skipped = [], []
    gov = root / "archive" / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    for name, body in _SKELETON.items():
        p = gov / name
        if p.exists():
            skipped.append(str(p))
            continue
        p.write_text(body, encoding="utf-8")
        created.append(str(p))
    # R163：两个**派生骨架**必须由 bootstrap 生成，否则新装插件永远缺：
    #   state.json        —— 状态机 schema + 空 objects（原先把 schema 与 data
    #                        混在一份文件，新用户只能"没有"或"带作者的 12 个对象"）
    #   .sink-ledger.json —— 下沉记录（没有下沉过 = 空记录，而不是"文件不存在"）
    # 二者都是 derived：可重建、非权威。写入器就是本函数。
    tmpl = paths.eng("archive", ".state-template.json")
    st_p = root / "state.json"
    if not st_p.exists():
        base = {}
        try:
            if tmpl.exists():
                base = json.loads(tmpl.read_text(encoding="utf-8"))
        except Exception:
            base = {}
        if base:
            base = dict(base)
            base["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            base["round"] = "—"
            base["objects"] = []
            base["generated_by"] = "bootstrap.py#init（空投影，尚无认知对象）"
            st_p.write_text(json.dumps(base, ensure_ascii=False, indent=1),
                            encoding="utf-8")
            created.append(str(st_p))
    else:
        skipped.append(str(st_p))
    sk_p = root / ".sink-ledger.json"
    if not sk_p.exists():
        sk_p.write_text(json.dumps(
            {"version": 1, "sinks": [],
             "note": "下沉记录：每轮把 SKILL 载荷迁出到 references 时追加一条。"
                     "空列表 = 尚未下沉过（不是文件缺失）。"}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        created.append(str(sk_p))
    else:
        skipped.append(str(sk_p))
    # R492 实测教训（sim3 202 ERR）：状态资产（landing-map/mechanism-cases/
    # essence-contract/carrier-manifest 等是**项目历史**）不得从引擎拷内容播种——
    # 那等于把作者的历史搬进新工作区，造出成片悬空链接/召回回归假红。
    # 正确形态＝R239 分流：fresh 态「尚未生成」由各检查降 WARN 观察项（见各检查
    # 的 fresh 分支），bootstrap 只建它确知为空的派生骨架（state.json/sink-ledger）。
    # 判据索引**不在此建**（R161 修正）：bootstrap 曾顺手建一个空
    # `.criteria-index.json`，随即被 WO 判据抓出「两个入口写同一字段＝双源」。
    # 判据不是字段而是一条关系；它的写入口只能是 add_criterion（确保存在 + 追加）。
    # bootstrap 建空壳会让"这个项目有哪些判据"出现第二个写者——而第二个写者
    # 不需要知道第一个加了什么。
    mark = root / INIT_MARK
    mark_info = None
    if not mark.exists():
        mark_info = {
            "initialized_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "engine_root": str(paths.ENGINE_ROOT),
            "engine_files": _engine_fingerprint(),
            "by": "bootstrap.py",
        }
        mark.write_text(json.dumps(mark_info, ensure_ascii=False, indent=1),
                        encoding="utf-8")
        created.append(str(mark))
    else:
        skipped.append(str(mark))
    return {"state": str(root), "created": created, "skipped": skipped,
            "mark": mark_info}


def _engine_fingerprint() -> dict:
    """引擎指纹：判据实现在多大程度上是这个状态史的解读器。

    不记版本号（人写的号会说谎），记**文件数与总字节**——可复算。
    """
    n = b = 0
    for p in (paths.ENGINE_ROOT / "scripts").glob("*.py"):
        if ".bak" in p.name:
            continue
        n += 1
        b += p.stat().st_size
    return {"scripts": n, "bytes": b}


def status(state_root) -> dict:
    """三态判定：initialized / legacy / uninitialized。

    R163 修正：`legacy` 的判据原为「archive 目录存在」。分发包实测打穿——
    引擎包里**必然**带 archive/（判据登记表在那里），于是新用户解包后一律被判
    legacy，`未初始化` 短路不触发，门禁直接报 57 项「你还没建立我的历史」。
    **目录存在 ≠ 状态就位**：可继承的状态是台账**真值**（archive/governance 三本），
    不是"有个同名目录"。故 legacy 的判据改为「有 archive 且有台账真值」。
    """
    root = Path(state_root)
    mark = (root / INIT_MARK).exists()
    has_arch = (root / "archive").is_dir()
    # R245：台账真值的判据统一到 paths.gov_books（唯一实现），
    # 避免 bootstrap 与「状态根解析」各自维护一份"什么算状态"。
    books = paths.gov_books(root)
    if mark:
        st = "initialized"
    elif any(books.values()):
        # 有台账真值可继承：这才是 legacy（历史遗留但状态在）
        st = "legacy"
    else:
        st = "uninitialized"
    return {"state": st, "mark": mark, "archive": has_arch, "gov_books": books}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="初始化认知状态根")
    ap.add_argument("--state", default=".")
    ap.add_argument("--status", action="store_true", help="只报三态，不建任何文件")
    a = ap.parse_args()
    if a.status:
        print(json.dumps(status(a.state), ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(init(a.state), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

def maturity(state_root):
    """状态成熟度：uninitialized / fresh / developing。

    R163：三态（uninit/legacy/initialized）说的是"接没接入"，本函数说"长没长出来"，
    是另一个量。分发包实测把两者混起来：新装的包 mark 已建、台账是骨架，
    于是所有**内容类**判据（R1 条目 / 历史 MANUAL 标记 / 案例数）全红——
    而那些是"本项目还没有历史"，不是"装配缺了"。

    判据用**数据行数**而不是"文件非空"：骨架本来就非空（schema 在里面）。
    一旦写了第一条，stage 自动变 developing，内容类判据恢复硬判——
    fresh 不是永久豁免，它随数据出现自动失效。
    """
    root = Path(state_root)
    st = status(root)
    if st["state"] == "uninitialized":
        return {"stage": "uninitialized", "data_rows": 0,
                "why": "无初始化标记且无可继承台账"}
    gov = root / "archive" / "governance"
    rows = 0
    for b in GOV:
        p = gov / b
        if not p.exists():
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ln in txt.split("\n"):
            if re.match(r"^\|\s*R?\d", ln) or re.match(r"^##\s*R\d+\b", ln) \
                    or re.match(r"^###\s*[NMDCR]\s*-\s*\d", ln):
                rows += 1
    stage = "fresh" if rows == 0 else "developing"
    age = _age_days(root)
    # R163：fresh 不是永久豁免。接入后长期没有任何台账登记，那就不再是
    # "还没长出来"，而是**接了却不用**——状态判据永远处于观察态，等于永久免检。
    # 阈值取 14 天：一轮迭代周期内该至少留下一条登记。超期降级为 fresh_stale，
    # 由门禁恢复正常硬判（不引入新判据，只撤销观察态）。
    if stage == "fresh" and age is not None and age > FRESH_MAX_DAYS:
        stage = "fresh_stale"
    return {"stage": stage, "data_rows": rows, "age_days": age,
            "why": {"fresh": "台账只有 schema、尚无登记条目",
                    "fresh_stale": "接入已 %s 天仍无任何台账登记（观察态超期）"
                                   % age,
                    "developing": "已积累 %d 条台账登记" % rows}[stage]}


def is_fresh(root):
    """R492：fresh 判定公共探针（供各检查把「尚未生成」降为观察项）。

    stage∈{fresh, uninitialized}＝台账尚无登记条目，状态资产是「还没长出来」
    而不是「缺失缺陷」。调用方应懒导入本函数（避免加载顺序耦合），异常时
    回落 False——判不了 fresh 就按硬判走，不得因探针失败误降级。
    """
    try:
        return maturity(root).get("stage") in ("fresh", "uninitialized")
    except Exception:
        return False


FRESH_MAX_DAYS = 14


def _age_days(root):
    """自初始化以来的天数；无标记或解析失败返回 None（不猜）。"""
    try:
        d = json.loads((Path(root) / INIT_MARK).read_text(encoding="utf-8"))
        t = d.get("initialized_at") or ""
        if not t:
            return None
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        return max(0, (now - dt).days)
    except Exception:
        return None
