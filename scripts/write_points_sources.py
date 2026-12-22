# -*- coding: utf-8 -*-
"""write_points 的源元数据读取（R372 自 write_points.py 拆出）。

包含真相源角色集合与 .stores.json 读取/角色/字段 schema/门禁模块发现，保持原实现逐字语义；
write_points 重导出这些符号，既有调用与审计行为不变。职责：解释结构化真相源自报的元数据，
不负责扫描写入点。
"""
import ast
import json
import re
from pathlib import Path

ROLE_OK = {"authoritative", "config", "derived", "state", "ledger", "manual", "retired"}
ROLE_SCHEMA_FREE = {"derived", "state"}
STORES_REL = "archive/.stores.json"


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _stores(root):
    d = _load(Path(root) / STORES_REL, {}) or {}
    return d.get("stores") or {}


def _meta(root, src):
    """角色与必填字段：总表优先；派生态可无 schema，其余回落文件内声明。"""
    m = _stores(root).get(src) or {}
    role = m.get("role") or _role(root, src)
    fields = m.get("fields") or None
    if fields:
        return role, "declared:" + ",".join(fields[:4])
    return role, (_schema(root, src) if role not in ROLE_SCHEMA_FREE else "n/a")


def _schema(root, src):
    """读源文件里的 schema 声明。jsonl 取首行对象。"""
    p = Path(root) / src
    try:
        if p.suffix == ".jsonl":
            first = p.read_text(encoding="utf-8").splitlines()[:1]
            if not first:
                return None
            d = json.loads(first[0])
        else:
            d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    for k in ("schema", "_schema", "fields", "_fields"):
        v = d.get(k)
        if isinstance(v, (dict, list)) and v:
            return k
    return None


def _role(root, src):
    p = Path(root) / src
    try:
        d = (json.loads(p.read_text(encoding="utf-8")) if p.suffix == ".json"
             else json.loads((p.read_text(encoding="utf-8").splitlines() or ["{}"])[0]))
    except (OSError, ValueError):
        return None
    for k in ("role", "_role"):
        v = d.get(k) if isinstance(d, dict) else None
        if v in ROLE_OK:
            return v
    return None


def _gate_modules(root):
    """cognition_gate 直接 import 或 `_mod("x")` 委托的模块名集合（消费强度三态用）。"""
    f = Path(root) / "scripts" / "cognition_gate.py"
    if not f.exists():
        return set()
    t = f.read_text(encoding="utf-8", errors="ignore")
    mods = set(re.findall(r'_mod\(\s*"([\w.]+)"', t))
    mods |= set(re.findall(r"^\s*(?:from|import)\s+([\w.]+)", t, re.M))
    return {m.split(".")[0] for m in mods}


def _has_func_ast(py, fn):
    """脚本里是否真有这个函数（申报持续性的解码器）。"""
    try:
        t = ast.parse(Path(py).read_text(encoding="utf-8", errors="ignore"))
    except (SyntaxError, OSError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
               for n in ast.walk(t))
