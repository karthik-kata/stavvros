"""What an outbound call, an event or a response carries, read from the AST.

Every helper answers None for "cannot tell". The detector skips what it cannot tell,
so a payload built at runtime is never reported as wrong.
"""
from __future__ import annotations

import ast
import re
from typing import Any, Iterator, Optional

FunctionNode = (ast.FunctionDef, ast.AsyncFunctionDef)


def _targets(fn: ast.AST) -> Iterator[tuple[str, ast.AST]]:
    """(name, value) for every simple assignment inside a function."""
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            yield ast.unparse(n.targets[0]), n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            yield ast.unparse(n.target), n.value


def _assigned_once(fn: ast.AST, name: str) -> bool:
    return sum(1 for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)) == 1


def _changed_later(fn: ast.AST, name: str) -> bool:
    """Whether a dict held in `name` is added to after it is built."""
    for n in ast.walk(fn):
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)) and ast.unparse(n.value) == name:
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and ast.unparse(n.func.value) == name \
                and n.func.attr in ("update", "setdefault", "pop", "clear"):
            return True
    return False


def dict_keys(node: Optional[ast.AST], fn: ast.AST) -> Optional[list[str]]:
    """The keys of a dict written out in the code, directly or through one local variable."""
    if isinstance(node, ast.Name):
        if not _assigned_once(fn, node.id) or _changed_later(fn, node.id):
            return None
        node = next((v for t, v in _targets(fn) if t == node.id), None)
    if isinstance(node, ast.Dict):
        if all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in node.keys):
            return [k.value for k in node.keys]
    return None


def call_sends(call: ast.Call, path: str, fn: ast.AST) -> dict[str, Optional[list[str]]]:
    """Body fields, header names and query parameters of one outbound HTTP call."""
    kws = {k.arg: k.value for k in call.keywords}
    if None in kws or len(call.args) > 1:      # **kwargs or extra positionals could carry anything
        return {"body": None, "headers": None, "query": None}
    if {"data", "content", "files"} & set(kws):
        body: Optional[list[str]] = None
    else:
        body = dict_keys(kws["json"], fn) if "json" in kws else []
    headers = dict_keys(kws["headers"], fn) if "headers" in kws else []
    query = dict_keys(kws["params"], fn) if "params" in kws else []
    if query is not None and "?" in path:
        query = query + [p.split("=")[0] for p in path.split("?", 1)[1].split("&") if p]
    return {"body": body, "headers": headers, "query": query}


def key_reads(fn: ast.AST, expr: str) -> list[dict[str, Any]]:
    """`expr["k"]` (required) and `expr.get("k")` (optional) anywhere in a function."""
    out: list[dict[str, Any]] = []
    for n in ast.walk(fn):
        key, required = None, True
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and ast.unparse(n.value) == expr:
            if isinstance(n.slice, ast.Constant):
                key = n.slice.value
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" \
                and ast.unparse(n.func.value) == expr and n.args and isinstance(n.args[0], ast.Constant):
            key, required = n.args[0].value, False
        if isinstance(key, str):
            out.append({"key": key, "line": n.lineno, "required": required})
    return sorted(out, key=lambda r: r["line"])


def response_use(fn: ast.AST, call: ast.Call) -> tuple[list[dict[str, Any]], bool]:
    """(keys read from this call's JSON response, whether the function returns that JSON as it is)."""
    holder = next((t for t, v in _targets(fn) if (v.value if isinstance(v, ast.Await) else v) is call), None)
    if not holder or not _assigned_once(fn, holder):
        return [], False
    json_call = f"{holder}.json()"
    names = [json_call] + [t for t, v in _targets(fn) if ast.unparse(v) == json_call and _assigned_once(fn, t)]
    reads = [r for name in names for r in key_reads(fn, name)]
    returns = any(isinstance(n, ast.Return) and n.value is not None and ast.unparse(n.value) in names for n in ast.walk(fn))
    return reads, returns


def awaited_results(fn: ast.AST) -> Iterator[tuple[str, ast.Call]]:
    """(variable, call) for `v = await something(...)` and `v = something(...)`."""
    for name, value in _targets(fn):
        value = value.value if isinstance(value, ast.Await) else value
        if isinstance(value, ast.Call) and name.isidentifier() and _assigned_once(fn, name):
            yield name, value


def url_default(node: ast.AST, const_name: str) -> Optional[str]:
    """The base URL a `*_URL` constant holds: a literal, or the fallback of an environment lookup.
    With no fallback, the variable's own name is the best guess at the service (PAYMENTS_URL -> payments)."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        return url_default(node.values[-1], const_name)
    env: Optional[str] = None
    if isinstance(node, ast.Call) and ast.unparse(node.func) in ("os.getenv", "getenv", "os.environ.get", "environ.get") and node.args:
        if len(node.args) > 1:
            return url_default(node.args[1], const_name)
        env = node.args[0].value if isinstance(node.args[0], ast.Constant) else None
    elif isinstance(node, ast.Subscript) and ast.unparse(node.value) in ("os.environ", "environ"):
        env = node.slice.value if isinstance(node.slice, ast.Constant) else None
    if not isinstance(env, str):
        return None
    stem = re.sub(r"(_SERVICE|_API)?(_BASE)?_URL$", "", env)
    return f"http://{stem.lower().replace('_', '-')}" if stem and stem != env else None
