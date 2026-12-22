# -*- coding: utf-8 -*-
"""warn_disposition · R238/R239 欠账期限律执行器（R372 自 cognition_gate.py 真拆出）。

职责：只读 .warn-disposition.json，把原始 WARN 分流到 observations/waived/closed/errors。
证据核验与角色表由 gate 以回调注入，保证作用域仍只由 paths 单源决定；本模块不写盘。
"""

from pathlib import Path
import json
import sys


def apply(warns, path, fresh=False, verify_closed=None, store_roles=None, host_state_evidence=None, trace=None):
    """R238 欠账期限律：观测分流 + 挂账期限化 + 逾期判红。R239 追加 closed 可核态。

    R239 补：分发包与作者仓的**适用性**不同
    ----------------------------------------
    欠账册随包分发（它是规则），但册子里写着作者仓的处置证据与休眠欠账：
    新装宿主没有 `.workbuddy/` 运行态、没有预算台账、没有历史链锚，
    于是 PKA K1 在隔离包里把 9 条"证据不可核/挂账脱钩"判红——不是造假，
    是把"本环境无从判"误判成"声明是假的"。

    两件事分开：
      · fresh 宿主（bootstrap.maturity=fresh）：宿主态证据 → SKIP；从未命中的
        debt/waived → SKIP（休眠，不是脱钩）。跳过**必须报出来**，不静默关判据。
      · mature 宿主（作者仓 / 已长出历史）：照旧逐条核验、脱钩判红。
    `fresh` 由调用方显式传入，默认 False（fail-closed，自证负例仍按 mature 判）。

    缺陷（用户质询「说不造假的就不处理了？一直挂着？」）
    --------------------------------------------------
    全仓只有寻址律有 `owner + due + 逾期判红` 的契约，其余 48 条裸 WARN 共用
    一个没有任何期限的通道。后果：告警可以无限期存在而**不构成任何人的义务**——
    "报数不判红"被写成了"永远不用处置"。这不是谨慎，是把欠账记成常态。

    第一性：一条告警只有四种物理去向，没有第五种
      obs     它不是告警量（文案自己写着"不判红/已分判/观测面"）→ 进观测通道，
              照常打印、不占告警计数；**不是删**，是恢复"告警通道只装必须处置的量"
      waived  真欠账且当前不可消除（跨宿主/历史不可复算）→ 必须带 owner+due+action，
              显示为"已挂账（至 X）"，逾期由本函数判红
      closed  真被处置完了（R239 追加）→ 必须带 `evidence` 可核指针，
              由 _verify_closed 核验路径存在 + 锚点命中；核验不过判红
      （default）未入册 → 保持 WARN。入册才予挂账：无册＝无限期＝未处置。

    判据量是「告警背后有没有人承接、有没有到期日」，不是「数字小不小」。
    """
    import datetime as _dt
    p = Path(path) / "archive" / ".warn-disposition.json"
    try:
        doc = json.loads(p.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError) as exc:
        return {"warnings": list(warns), "observations": [], "waived": [],
                "closed": [],
                "errors": ["欠账期限律不可执行（%s）：%d 条告警未分流、无期限"
                           % (str(exc)[:60], len(warns))]}
    ents = doc.get("entries") or []
    today = _dt.date.today().isoformat()
    kept, obs, waived, errs, closed, skips = [], [], [], [], [], []
    _stores = store_roles()

    # R239 独立核验：closed 是"已处置"，它的证据必须**每轮都核**，与告警是否
    # 出现无关。若只在命中告警时核验，则那条告警一消失（往往正是因为已被处置），
    # closed 就永远不再被检查——一句声明躺进册子，谁也发现不了它是假的。
    _closed_bad = set()
    for e in ents:
        if e.get("class") != "closed":
            continue
        ok, why = verify_closed(e.get("evidence"))
        if not ok:
            if fresh and host_state_evidence(e.get("evidence"), _stores):
                # 证据不可核 ≠ 告警不复存在：fresh 宿主真触发同类告警时保留它。
                _closed_bad.add(e.get("id"))
                skips.append("SKIP %s（closed 证据属宿主态，fresh 安装内不可核：%s）"
                             % (e.get("id"), why))
                continue
            _closed_bad.add(e.get("id"))
            errs.append("欠账处置律：%s 标记已处置但证据不可核（%s）——"
                        "处置须留痕，声明不算处置" % (e.get("id"), why))
            continue
        closed.append("%s 已处置（%s｜%s）" % (e.get("id"), e.get("closed_at") or "-",
                                            str(e.get("evidence"))[:56]))

    hit_ids = set()
    for w in warns:
        hit = None
        for e in ents:
            m = e.get("match") or ""
            if m and m in w:
                hit = e
                break
        if hit is None:
            kept.append(w)
            continue
        hit_ids.add(hit.get("id"))
        if hit.get("class") == "closed":
            if hit.get("id") in _closed_bad:
                kept.append(w)  # 证据不可核＝实际未处置，告警不得就此消失
            continue
        if hit.get("class") == "obs":
            obs.append("%s ｜ %s" % (hit.get("id"), w))
            continue
        due, owner = str(hit.get("due") or ""), hit.get("owner") or ""
        if len(due) < 10 or not owner:
            errs.append("欠账期限律：%s 无 owner/due——挂账不是处置" % hit.get("id"))
            kept.append(w)
            continue
        if due < today:
            errs.append("欠账期限律：%s 逾期未处置（due %s｜%s）——动作：%s"
                        % (hit.get("id"), due, (hit.get("why") or "")[:28],
                           (hit.get("action") or "")[:36]))
            kept.append(w)
            continue
        waived.append("%s 至 %s ｜ %s" % (hit.get("id"), due, w))

    # R239 脱钩检测：册子里的 debt/waived 若一条告警都命中不到，只有两种可能，
    # 两种都必须由人收口，不许躺着：
    #   a) 已被真处置，告警消失 —— 应转 closed 并给出可核证据
    #   b) 告警文案漂移，match 失效 —— 应修正 match
    # 躺着不动＝欠账册与现况脱钩＝"挂账"退化成"不处置"。
    for e in ents:
        c = e.get("class")
        if c not in ("debt", "waived"):
            continue
        if e.get("id") in hit_ids:
            continue
        # R239：fresh 宿主的"没命中"不等于"挂着不处置"——它还没有长出会触发
        # 该类告警的历史。休眠项报 SKIP，不判红；成熟宿主的未命中仍是脱钩。
        if fresh:
            skips.append("SKIP %s（%s 休眠：fresh 态尚无此类告警，不判脱钩）"
                         % (e.get("id"), c))
            continue
        # R239：告警之所以可能"不出现"，还有第三种与处置无关的原因——**判据在本环境
        # 不适用**。隔离副本（PORT）里没有 peer skill，寻址律、跨域召回这些判据
        # 一律 NA，于是依赖 peer 的条目一条告警也命中不到。此时判"挂着不处置"是
        # 判错了物理量：不是没人处置，是此处无从判。
        # 故册子条目可声明 `requires`（如 peer:bid-tech-proposal）；依赖不在场时
        # 单列 SKIP 并**报出来**（静默跳过＝把判据关掉），不计脱钩。
        _req = str(e.get("requires") or "").strip()
        if _req.startswith("peer:"):
            _pn = _req.split(":", 1)[1]
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import peers as _pe
                _here = _pe.root(_pn)
            except Exception as _exc:  # noqa: BLE001
                if trace:
                    trace("warn_disposition.apply", 4703, _exc)
                _here = None
            if not _here:
                skips.append("SKIP %s（%s 不在本机，判据不适用）" % (e.get("id"), _pn))
                continue
        errs.append("欠账脱钩：%s（%s）未命中任何告警——已处置须转 closed 并附可核"
                    "证据；match 漂移须修正 match。躺着不动＝挂着不处置"
                    % (e.get("id"), c))
    return {"warnings": kept, "observations": obs, "waived": waived,
            "closed": closed, "skips": skips, "errors": errs}


