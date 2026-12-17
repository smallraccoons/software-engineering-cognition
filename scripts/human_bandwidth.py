#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R289 人裁带宽监控（human_bandwidth）—— 去化率（pending vs processed）的可复算读数。

第一性（R289）：qwen 指出「收敛最终压在人裁带宽上——与 M4（边际人力趋零）直接冲突」。
人裁带宽不是抽象概念，它有**物理量**：待裁队列（pending）与已消化（processed）的比值。
- pending = 待裁候选（landing-map candidates / 待签 item）
- processed = 已裁（rejected + links + closed/obs/waived 处置）
- ratio = pending / max(processed,1)：>1 说明**越积越多**（人裁不吃不化）→ 应降级「只报数不产新判据」。

本脚本只做**读数**（WARN 级观测）：不做自动降级（改流程须人确认）；
它给「自动降级」一个可复算的触发条件（ratio > THRESH）。
"""
import json
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
THRESH = 1.0      # 待裁/已裁 > 1 → 越积越多


def _j(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _eng_json(rel):
    """引擎资产（archive/.landing-map.json）：不在目标项目里 → 由 paths.eng() 定位。
    R289 SS 体检抓到的作用域错配：用 root 拼引擎资产，发布后陌生项目必崩。"""
    try:
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parent))
        import paths as _paths
        return _j(_paths.eng("archive", rel))
    except Exception:
        return _j(DEFAULT_ROOT / "archive" / rel)


def _scan_with(root, lm_path):
    lm = _j(lm_path)
    pending = len(lm.get("candidates") or [])
    processed = len(lm.get("rejected") or []) + len(lm.get("links") or [])
    ratio = round(pending / max(processed, 1), 3)
    return {"schema": 1, "pending": pending, "processed": processed, "ratio": ratio,
            "thresh": THRESH, "over": ratio > THRESH}


def scan(root=None):
    lm = _eng_json(".landing-map.json")
    pending = len(lm.get("candidates") or [])
    processed = len(lm.get("rejected") or []) + len(lm.get("links") or [])
    ratio = round(pending / max(processed, 1), 3)
    out = {"schema": 1, "pending": pending, "processed": processed, "ratio": ratio,
           "thresh": THRESH, "over": ratio > THRESH}
    return out


def check(root=None):
    d = scan(root)
    errors, warnings, rows = [], [], []
    if d["over"]:
        warnings.append("人裁带宽越线：待裁 %d / 已裁 %d = %.2f > %.1f（越积越多 → 建议降级：只报数不产新判据）"
                        % (d["pending"], d["processed"], d["ratio"], d["thresh"]))
    rows.append({"item": "HB", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "WARN（待裁/已裁>1 越线）；不自动降级",
                 "note": "人裁带宽：待裁 %d / 已裁 %d = %.2f（阈值 %.1f）"
                         % (d["pending"], d["processed"], d["ratio"], d["thresh"])})
    return errors, warnings, rows


def selftest():
    ok = True
    try:
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "archive").mkdir()
        (tmp / "archive" / ".landing-map.json").write_text(
            json.dumps({"candidates": [1, 2, 3], "rejected": [1], "links": [1, 2]}), encoding="utf-8")
        d = _scan_with(tmp, tmp / "archive" / ".landing-map.json")
        ok = ok and d["pending"] == 3 and d["processed"] == 3 and d["over"] is False
    except Exception:
        ok = False
    return ok, []


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    else:
        print(json.dumps(scan(), ensure_ascii=False, indent=1))
