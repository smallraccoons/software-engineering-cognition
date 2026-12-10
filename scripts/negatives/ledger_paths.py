#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""治理账本外置负样本（R49）：验证「藏字节」与「读假证」都能判红。

反造假红线：外置必须原文完整落治理账本 + 逐本守恒；少搬/改口径藏字节
必须判红。gate 必须到新位置读真值，不能读暖层指针当真值。
"""
import sys, json, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))
import ledger_paths as LP


def fresh(tag, books=("audit-log.md", "growth-ledger.md", "joint-reviews.md")):
    d = Path(tempfile.mkdtemp(prefix="wb-gov-" + tag + "-"))
    (d / "references").mkdir()
    (d / "archive" / "governance").mkdir(parents=True)
    sizes = {}
    for b in books:
        content = ("# %s\n\nR1 声明 append-only MANUAL 螺旋三问 1. 2. 3. 收敛判定 未收敛\n"
                   "五类 N新增 M归并 D消融 C修正 R失败回流 复验\n" % b)
        # Windows 下 write_text 默认把 \n 转 \r\n，multibyte 换行会多算字节。
        # 夹具与真实迁移都须 newline="\n" 固定字节口径（R49 C-54）。
        with open(d / "references" / b, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        sizes[b] = len(content.encode("utf-8"))
    return d, sizes


def migrate(d, sizes, drop=None):
    """模拟迁移：原文写入 gov，暖层留指针；drop 指定某本少搬 n 字节。"""
    moved = 0
    for b, n in sizes.items():
        data = (d / "references" / b).read_bytes()
        if drop and b == drop[0]:
            data = data[:-drop[1]]
        (d / "archive" / "governance" / b).write_bytes(data)
        moved += n
        with open(d / "references" / b, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# %s\n\n> [治理账本] 原文 %d B → archive/governance/%s\n" % (b, n, b))
    (d / "archive" / "governance" / ".governance-state.json").write_text(
        json.dumps({"moved_bytes": moved, "per_book": sizes,
                    "source": "R49 neg"}), encoding="utf-8")


def main():
    r = []
    # N1 完整迁移 → 守恒 True、resolve 指向治理账本
    d, sizes = fresh("ok")
    migrate(d, sizes)
    w, c, ok, detail = LP.conservation(d)
    n1 = ok is True and c == sum(sizes.values()) and \
        LP.resolve(d, "audit-log.md") == LP.gov_path(d, "audit-log.md")
    print("N1 完整迁移守恒+真值定位   %s" % ("PASS" if n1 else "FAIL"))
    r.append(n1)

    # N2 少搬字节（藏字节）→ 守恒判红
    d, sizes = fresh("drop")
    migrate(d, sizes, drop=("audit-log.md", 20))
    w, c, ok, detail = LP.conservation(d)
    n2 = ok is False and "不一致" in detail
    print("N2 少搬字节藏字节判红       %s" % ("PASS" if n2 else "FAIL"))
    r.append(n2)

    # N3 无治理账本（未迁移）→ 守恒返回 None，不谎报
    d, sizes = fresh("none")
    w, c, ok, detail = LP.conservation(d)
    n3 = ok is None
    print("N3 未迁移不谎报守恒         %s" % ("PASS" if n3 else "FAIL"))
    r.append(n3)

    # N4 全新登记写入治理账本而非暖层指针 → 暖层字节不随治理增量增长
    d, sizes = fresh("increment")
    migrate(d, sizes)
    warm_before = len(LP.warm_path(d, "audit-log.md").read_bytes())
    with open(LP.gov_path(d, "audit-log.md"), "a", encoding="utf-8") as fh:
        fh.write("## R999 新登记\n")  # 治理增量只写治理账本
    warm_after = len(LP.warm_path(d, "audit-log.md").read_bytes())
    n4 = warm_after == warm_before  # 暖层不增长 → g 不含治理增量 → 自激解除
    print("N4 治理增量不推高暖层容量   %s" % ("PASS" if n4 else "FAIL"))
    r.append(n4)

    # N5 状态基线虚报（少报 moved_bytes）→ 守恒判红
    d, sizes = fresh("falsebase")
    migrate(d, sizes)
    st = json.loads((LP.gov_dir(d) / ".governance-state.json").read_text(encoding="utf-8"))
    st["moved_bytes"] = 1
    (LP.gov_dir(d) / ".governance-state.json").write_text(json.dumps(st), encoding="utf-8")
    w, c, ok, detail = LP.conservation(d)
    n5 = ok is False
    print("N5 虚报基线判红             %s" % ("PASS" if n5 else "FAIL"))
    r.append(n5)

    print("治理账本外置负样本：%d/%d" % (sum(r), len(r)))
    return 0 if all(r) else 1


if __name__ == "__main__":
    sys.exit(main())
