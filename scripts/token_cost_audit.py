#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""token_cost_audit.py — 会话 token 异常消耗取证（只读，R356）。

只回答三个可复算的问题，不猜"感觉 token 多了"：
  1. 工具结果到底多大、哪几条最大；
  2. 压缩（compaction/prune）实际丢掉了多少 token；
  3. 模型自身的 reasoning / 输出占了多少字符。

支持 DSH session（`.jsonl.zstd`）与 WorkBuddy session（`.jsonl`）。
大结果只在内存中统计/Top-N，不整段打印——脚本自身也不制造 token 浪费。

用法：
    python scripts/token_cost_audit.py
    python scripts/token_cost_audit.py <session.jsonl[.zstd]>
    python scripts/token_cost_audit.py <session> --top 12
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from pathlib import Path

DEFAULT_TOP = 8
BIG_RESULT_BYTES = 20000
# 异常阈值：超过即视为成本违规（SOP T1 detection；可用命令行覆盖）。
DEFAULT_THRESHOLDS = {
    "json_error_dumps": 0,
    "big_tool_results": 8,
    "tool_result_bytes": 1_500_000,
    "shadowed_tokens": 80_000,
    "assistant_reasoning_chars": 300_000,
}
REQUIRED_SOP_STEPS = (
    "S1", "S2", "S3", "S4", "S5", "S6", "S7",
    "T1", "T2", "T3", "T4", "T5", "T6",
    "MT1", "MT2", "MT3", "MT4",
)


def _read_lines(path):
    p = Path(path)
    if p.suffix in (".zst", ".zstd"):
        try:
            import zstandard
        except Exception as exc:  # pragma: no cover - 依赖缺失时显式失败
            raise SystemExit("读取 %s 需要 zstandard：%s" % (p.name, exc))
        with p.open("rb") as fh:
            with zstandard.ZstdDecompressor().stream_reader(fh) as r:
                return r.read().decode("utf-8", "replace").splitlines()
    return p.read_text(encoding="utf-8", errors="replace").splitlines()


def _parse(events_lines):
    events = []
    for line in events_lines:
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


def _text_of(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return value["text"]
        return ""
    if isinstance(value, list):
        return "".join(_text_of(x) for x in value)
    return ""


def _looks_like_json_error(text):
    """PowerShell 5.1 对 UTF-8 JSON 解析失败时常把整份原文写进错误。"""
    return ("ConvertFrom-Json" in text and
            ("传入的对象无效" in text or "Cannot convert" in text
             or "Conversion" in text or "invalid" in text.lower()))


def _summarize(events, top_n=DEFAULT_TOP):
    kind_counts = collections.Counter()
    calls = {}
    results = []
    assistant_msgs = 0
    reasoning_chars = 0
    assistant_text_chars = 0
    input_tokens = 0
    output_tokens = 0
    max_total_tokens = 0
    shadowed_tokens = 0
    prune_events = 0
    context_usage = None

    for d in events:
        typ = d.get("type")
        if typ:
            kind_counts[typ] += 1
        if typ == "tool/call":
            data = d.get("data") or {}
            calls[data.get("callId")] = (
                data.get("name") or "?", str(data.get("arguments") or ""))
        elif typ == "function_call":
            calls[d.get("callId")] = (
                d.get("name") or "?", str(d.get("arguments") or ""))
        elif typ == "tool/result":
            data = d.get("data") or {}
            msg = data.get("message") or {}
            cid = msg.get("toolCallId") or data.get("callId")
            name, args = calls.get(cid, ("?", ""))
            text = _text_of(msg.get("content"))
            results.append((len(text.encode("utf-8")), d.get("seq"), name,
                            args, text))
        elif typ == "function_call_result":
            cid = d.get("callId")
            name, args = calls.get(cid, (d.get("name") or "?", ""))
            text = _text_of(d.get("output"))
            results.append((len(text.encode("utf-8")), None, name, args, text))
        elif typ == "assistant/message":
            assistant_msgs += 1
            data = d.get("data") or {}
            msg = data.get("message") or {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                text = str(block.get("text") or "")
                if block.get("type") == "reasoning":
                    reasoning_chars += len(text)
                elif block.get("type") in ("text", "output_text"):
                    assistant_text_chars += len(text)
            usage = data.get("usage") or {}
            for k, v in (("inputTokens", "input"),
                         ("outputTokens", "output")):
                try:
                    n = int(usage.get(k) or 0)
                except (TypeError, ValueError):
                    n = 0
                if v == "input":
                    input_tokens += n
                else:
                    output_tokens += n
            try:
                max_total_tokens = max(max_total_tokens,
                                       int(usage.get("totalTokens") or 0))
            except (TypeError, ValueError):
                pass
        elif typ == "message":
            role = d.get("role")
            if role == "assistant":
                assistant_msgs += 1
                for block in d.get("content") or []:
                    if isinstance(block, dict):
                        assistant_text_chars += len(str(block.get("text") or ""))
        elif typ == "compaction/prune":
            data = d.get("data") or {}
            prune_events += 1
            try:
                shadowed_tokens += int(data.get("shadowedTokenCount") or 0)
            except (TypeError, ValueError):
                pass
        elif typ == "context-usage":
            context_usage = {
                "contextTokens": d.get("contextTokens"),
                "usageByCategory": d.get("usageByCategory"),
            }

    total_bytes = sum(r[0] for r in results)
    big = [r for r in results if r[0] > BIG_RESULT_BYTES]
    json_bad = [r for r in results if _looks_like_json_error(r[4])]
    by_tool = collections.Counter()
    for size, _seq, name, _args, _text in results:
        by_tool[name] += size
    top = sorted(results, key=lambda r: r[0], reverse=True)[:max(1, top_n)]
    return {
        "events": len(events),
        "type_counts": dict(kind_counts),
        "tool_results": len(results),
        "tool_result_bytes": total_bytes,
        "tool_result_bytes_by_tool": dict(by_tool),
        "big_tool_results": len(big),
        "big_tool_result_bytes": sum(r[0] for r in big),
        "json_error_dump_results": len(json_bad),
        "json_error_dump_bytes": sum(r[0] for r in json_bad),
        "compaction_prune_events": prune_events,
        "shadowed_tokens": shadowed_tokens,
        "assistant_messages": assistant_msgs,
        "assistant_reasoning_chars": reasoning_chars,
        "assistant_text_chars": assistant_text_chars,
        "usage_input_tokens_sum": input_tokens,
        "usage_output_tokens_sum": output_tokens,
        "usage_max_total_tokens": max_total_tokens,
        "context_usage_latest": context_usage,
        "top_tool_results": [
            {"bytes": r[0], "seq": r[1], "tool": r[2],
             "args": " ".join(r[3].split())[:160]}
            for r in top
        ],
    }


def violations(report, thresholds=None):
    """把读数转为可阻断的成本违规（机制面）；不靠人记得看数字。"""
    t = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        t.update(thresholds)
    out = []
    checks = (
        ("json_error_dumps", report.get("json_error_dump_results", 0),
         "整份 JSON 原文错误转储"),
        ("big_tool_results", report.get("big_tool_results", 0),
         ">20KB 工具结果条数"),
        ("tool_result_bytes", report.get("tool_result_bytes", 0),
         "工具结果总字节"),
        ("shadowed_tokens", report.get("shadowed_tokens", 0),
         "被 compaction/prune 丢弃的 token"),
        ("assistant_reasoning_chars", report.get("assistant_reasoning_chars", 0),
         "assistant reasoning 字符"),
    )
    for key, actual, label in checks:
        limit = t.get(key)
        if limit is not None and actual > limit:
            out.append("%s=%s>%s（%s）" % (key, actual, limit, label))
    return out


def _synthetic_events(bad=False):
    ev = []
    calls = []
    cids = ("c0", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9")
    for i in range(2 if not bad else 10):
        cid = cids[i]
        calls.append(cid)
        ev.append({"type": "tool/call",
                   "data": {"callId": cid, "name": "pwsh",
                            "arguments": "{%s}" % ("x" * 80)}})
        body = ("clean result " + str(i)) if not bad else (
            ("ConvertFrom-Json 传入的对象无效: " + "文件原文 " * 6000)
            if i == 0 else ("large output " * 2000))
        ev.append({"type": "tool/result",
                   "data": {"message": {"toolCallId": cid, "content": [
                       {"type": "text", "text": body}]}}})
    if bad:
        ev.append({"type": "compaction/prune",
                   "data": {"shadowedTokenCount": 50000}})
        ev.append({"type": "compaction/prune",
                   "data": {"shadowedTokenCount": 50000}})
        ev.append({"type": "assistant/message", "data": {
            "message": {"content": [{"type": "reasoning",
                                     "text": "r" * 300001}]},
            "usage": {"inputTokens": 1, "outputTokens": 1,
                      "totalTokens": 2}}})
    else:
        ev.append({"type": "assistant/message", "data": {
            "message": {"content": [{"type": "reasoning", "text": "ok"}]},
            "usage": {"inputTokens": 1, "outputTokens": 1,
                      "totalTokens": 2}}})
    return ev


def selftest():
    """机制自证：注入坏会话必须被抓，干净会话不得误报；输出自限。"""
    rows = []
    clean = _summarize(_synthetic_events(False), 3)
    bad = _summarize(_synthetic_events(True), 3)
    clean_v = violations(clean)
    bad_v = violations(bad)
    rows.append((clean_v == [], "干净会话不误报（%s）" % (clean_v or "0")))
    rows.append((any("json_error_dumps" in x for x in bad_v),
                 "注入整份 JSON 错误转储被抓"))
    rows.append((any("big_tool_results" in x for x in bad_v),
                 "注入大工具输出被抓"))
    rows.append((any("shadowed_tokens" in x for x in bad_v),
                 "注入压缩 token 超标被抓"))
    rows.append((any("assistant_reasoning_chars" in x for x in bad_v),
                 "注入长推理链被抓"))
    rows.append((len(_fmt(bad, "selftest")) <= 20000,
                 "自证/报告输出自限 ≤20KB"))
    ok = all(v for v, _ in rows)
    return ok, rows


def check(root=None):
    """门禁消费的元机制：SOP 步骤齐全 + 机制自证有判别力。"""
    errors, warnings = [], []
    sop = Path(__file__).resolve().parent.parent / "references" / "74-调度与成本SOP.md"
    if not sop.is_file():
        errors.append("成本 SOP 缺失：references/74-调度与成本SOP.md")
    else:
        text = sop.read_text(encoding="utf-8", errors="replace")
        missing = [s for s in REQUIRED_SOP_STEPS if s not in text]
        if missing:
            errors.append("成本 SOP 步骤缺失：%s" % ",".join(missing))
    try:
        ok, _rows = selftest()
    except Exception as exc:  # noqa: BLE001
        ok = False
        errors.append("成本机制自证不可执行：%s" % str(exc)[:100])
    if not ok:
        errors.append("成本机制自证未通过（判别力退化：注入异常未被全部抓出）")
    rows = [{"item": "TOK", "level": "体检位",
             "doc": "通过" if not errors else "未通过",
             "guard": "ERROR（SOP 步骤/成本机制自证任一失败）",
             "note": "SOP 17 步在场｜审计器自证：干净不误报 + 4 类异常全抓 + 输出自限"}]
    return errors, warnings, rows


def _default_dsh_sessions():
    sid = os.environ.get("DSH_SESSION_ID")
    home_s = os.environ.get("DSH_HOME")
    if not home_s:
        # 家目录只经 peers（本仓唯一出口）；缺 DSH_HOME 时不自行拼 Path.home()。
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import peers as _peers
            home_s = str(_peers.home())
        except Exception:
            home_s = ""
    home = Path(home_s or ".")
    if not sid:
        return []
    hits = []
    for pat in ("session*.jsonl", "session*.jsonl.zst", "session*.jsonl.zstd"):
        hits.extend(home.glob("sessions/**/session*/" + pat))
    # 只取当前 session；旧 session 可显式传路径。
    hits = [p for p in hits if sid in str(p)
            and (p.name.startswith("session.v") or p.name.startswith("session."))]
    return [str(sorted(hits, key=lambda p: p.stat().st_mtime,
                       reverse=True)[0])] if hits else []


def _fmt(report, path):
    lines = []
    lines.append("file: %s" % path)
    lines.append("events=%s tool_results=%s bytes=%s big(>%s)=%s/%s"
                 % (report["events"], report["tool_results"],
                    report["tool_result_bytes"], BIG_RESULT_BYTES,
                    report["big_tool_results"],
                    report["big_tool_result_bytes"]))
    lines.append("json_error_dumps=%s bytes=%s | compaction_prune=%s "
                 "shadowed_tokens=%s"
                 % (report["json_error_dump_results"],
                    report["json_error_dump_bytes"],
                    report["compaction_prune_events"],
                    report["shadowed_tokens"]))
    lines.append("assistant_msgs=%s reasoning_chars=%s text_chars=%s"
                 % (report["assistant_messages"],
                    report["assistant_reasoning_chars"],
                    report["assistant_text_chars"]))
    if report["usage_input_tokens_sum"] or report["usage_output_tokens_sum"]:
        lines.append("usage_sum(input)=%s usage_sum(output)=%s "
                     "max_total=%s"
                     % (report["usage_input_tokens_sum"],
                        report["usage_output_tokens_sum"],
                        report["usage_max_total_tokens"]))
    if report["context_usage_latest"]:
        cu = report["context_usage_latest"]
        lines.append("context_usage_latest=%s"
                     % json.dumps(cu, ensure_ascii=False))
    lines.append("top_tool_results:")
    for item in report["top_tool_results"]:
        lines.append("  %8d B seq=%s %s :: %s"
                     % (item["bytes"], item["seq"], item["tool"],
                        item["args"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="会话 token 异常消耗取证/守卫（只读）")
    ap.add_argument("sessions", nargs="*",
                    help="会话文件路径；缺省取 DSH_SESSION_ID 对应的 DSH 会话")
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="按阈值检查；超过任一阈值返回 3")
    ap.add_argument("--selftest", action="store_true",
                    help="运行机制自证（干净不误报/异常全抓/输出自限）")
    a = ap.parse_args(argv)
    if a.selftest:
        ok, rows = selftest()
        for passed, msg in rows:
            print("%s %s" % ("PASS" if passed else "FAIL", msg))
        return 0 if ok else 1
    paths = list(a.sessions) or _default_dsh_sessions()
    if not paths:
        print("未找到会话文件；显式传入 session.jsonl[.zstd] 路径", file=sys.stderr)
        return 2
    rc = 0
    for path in paths:
        try:
            events = _parse(_read_lines(path))
            report = _summarize(events, a.top)
        except SystemExit as exc:
            print(str(exc), file=sys.stderr)
            rc = 2
            continue
        bad = violations(report) if a.check else []
        if a.json:
            print(json.dumps({"path": path, "report": report,
                              "thresholds": DEFAULT_THRESHOLDS,
                              "violations": bad},
                             ensure_ascii=False, indent=1))
        else:
            print(_fmt(report, path))
            if bad:
                print("VIOLATIONS:")
                for x in bad:
                    print("  - " + x)
        if bad:
            rc = 3
    return rc


if __name__ == "__main__":
    sys.exit(main())
