"""Extract facts from Python/FastAPI services with the standard-library AST.

Everything here is deterministic: no LLM, no imports of the scanned code.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from ..models import CodeFact
from .payloads import FunctionNode, awaited_results, call_sends, dict_keys, key_reads, response_use, url_default

SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__", "site-packages", "dist", "build", ".tox"})

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
_camel = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def tokenize(*parts: Any) -> list[str]:
    """Lower-case word tokens from identifiers, paths and prose."""
    out: list[str] = []
    for p in parts:
        if p is None:
            continue
        s = _camel.sub(" ", str(p))
        for t in re.split(r"[^a-zA-Z0-9]+", s.lower()):
            if t and not t.isdigit():
                out.append(t)
                if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
                    out.append(t[:-1])  # crude singular: "refunds" -> "refund"
    return out


def normalize_path(path: str) -> str:
    """'/orders/{order_id}/void' -> '/orders/{}/void'."""
    p = re.sub(r"\{[^}]*\}", "{}", path.strip())
    return p.rstrip("/") or "/"


@dataclass
class CodeIndex:
    root: Path
    facts: list[CodeFact] = field(default_factory=list)
    files: dict[str, list[str]] = field(default_factory=dict)   # rel path -> source lines
    warnings: list[str] = field(default_factory=list)           # things that could not be read
    incomplete: set[str] = field(default_factory=set)           # services with unread or unresolved code
    dynamic_topics: set[str] = field(default_factory=set)   # services that publish to a topic named at runtime

    def of(self, kind: str, service: Optional[str] = None) -> list[CodeFact]:
        return [f for f in self.facts if f.kind == kind and (service is None or f.service == service)]

    def by_id(self, fid: str) -> Optional[CodeFact]:
        return next((f for f in self.facts if f.id == fid), None)


def _lit(node: Optional[ast.AST]) -> Any:
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _kw(call: ast.Call, key: str) -> Optional[ast.AST]:
    return next((k.value for k in call.keywords if k.arg == key), None)


def _names_in(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


class RouterMap:
    """Where each APIRouter ends up: its own prefix plus every `include_router(..., prefix=)` above it,
    followed across the modules of one service."""

    def __init__(self, scanner: "_ServiceScanner") -> None:
        self.scanner = scanner
        self.modules: dict[str, tuple[str, ...]] = {}            # file -> dotted module parts
        self.own: dict[tuple[str, str], str] = {}                # (file, var) -> APIRouter(prefix=)
        self.imports: dict[str, dict[str, tuple]] = {}           # file -> alias -> ("module", file) | ("symbol", file, name)
        self.mounts: dict[tuple[str, str], list[tuple[tuple[str, str], str]]] = {}   # child -> [(parent, prefix)]
        for rel, _ in scanner.trees:
            parts = (scanner.root / rel).relative_to(scanner.dir).with_suffix("").parts
            self.modules[rel] = parts[:-1] if parts and parts[-1] == "__init__" else parts
        for rel, tree in scanner.trees:
            for node in tree.body:
                if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                        and isinstance(node.value, ast.Call) and _name(node.value.func) in ("APIRouter", "FastAPI")):
                    self.own[(rel, node.targets[0].id)] = self._prefix(rel, node.value)
        for rel, tree in scanner.trees:
            self.imports[rel] = self._imports(rel, tree)
        for rel, tree in scanner.trees:
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "include_router":
                    arg = n.args[0] if n.args else _kw(n, "router")
                    parent, child = self.resolve(rel, n.func.value), self.resolve(rel, arg)
                    if parent and child:
                        self.mounts.setdefault(child, []).append((parent, self._prefix(rel, n)))

    def _prefix(self, rel: str, call: ast.Call) -> str:
        node = _kw(call, "prefix")
        if node is None:
            return ""
        value = self.scanner._resolve(node)
        if isinstance(value, str):
            return value
        self.scanner.index.warnings.append(f"{rel}:{call.lineno}: router prefix `{ast.unparse(node)}` is not a literal; ignored")
        self.scanner.index.incomplete.add(self.scanner.service)
        return ""

    def _file(self, parts: tuple[str, ...]) -> Optional[str]:
        """The file for a dotted module; absolute imports may carry packages above the service folder."""
        for start in range(len(parts)):
            tail = parts[start:]
            for rel, mod in self.modules.items():
                if mod == tail:
                    return rel
        return None

    def _imports(self, rel: str, tree: ast.Module) -> dict[str, tuple]:
        out: dict[str, tuple] = {}
        package = self.modules[rel] if rel.endswith("__init__.py") else self.modules[rel][:-1]
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                base = package[: max(0, len(package) - node.level + 1)] if node.level else ()
                base = tuple(base) + tuple(node.module.split(".") if node.module else ())
                for a in node.names:
                    sub = self._file(base + (a.name,))
                    if sub:
                        out[a.asname or a.name] = ("module", sub)
                        continue
                    src = self._file(base) if base else next((f for f, m in self.modules.items() if m == ()), None)
                    if src:
                        out[a.asname or a.name] = ("symbol", src, a.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    src = self._file(tuple(a.name.split(".")))
                    if src:
                        out[a.asname or a.name] = ("module", src)
        return out

    def resolve(self, rel: str, node: Optional[ast.AST], depth: int = 0) -> Optional[tuple[str, str]]:
        """The (file, variable) of the router an expression names."""
        if depth > 8 or node is None:
            return None
        if isinstance(node, ast.Name):
            if (rel, node.id) in self.own:
                return (rel, node.id)
            hit = self.imports.get(rel, {}).get(node.id)
            if hit and hit[0] == "symbol":
                return self.resolve(hit[1], ast.Name(id=hit[2]), depth + 1)
            return None
        if isinstance(node, ast.Attribute):
            hit = self.imports.get(rel, {}).get(ast.unparse(node.value))
            if hit and hit[0] == "module":
                return self.resolve(hit[1], ast.Name(id=node.attr), depth + 1)
        return None

    def prefixes(self, rel: str, owner: ast.AST) -> list[str]:
        key = self.resolve(rel, owner)
        return self._full(key, frozenset()) if key else []

    def _full(self, key: tuple[str, str], seen: frozenset) -> list[str]:
        mounts = [m for m in self.mounts.get(key, []) if m[0] not in seen and m[0] != key]
        if not mounts:
            return [self.own[key]]
        out = [above + prefix + self.own[key] for parent, prefix in mounts for above in self._full(parent, seen | {key})]
        return list(dict.fromkeys(out))


class _ServiceScanner:
    def __init__(self, root: Path, service: str, service_dir: Path, index: CodeIndex) -> None:
        self.root, self.service, self.dir, self.index = root, service, service_dir, index
        self.constants: dict[str, Any] = {}
        self.trees: list[tuple[str, ast.Module]] = []
        self.routers: Optional[RouterMap] = None
        self.urls: dict[str, str] = {}                  # *_URL constants of the whole service
        self.default_headers = False                    # a client adds headers to every request
        self.classes: dict[int, str] = {}               # id(function node) -> class it belongs to
        self.instances: dict[str, str] = {}             # "payments" or "self.payments" -> class name
        self.wrappers: dict[tuple[Optional[str], str], list[CodeFact]] = {}  # functions that return a response

    # -- helpers ----------------------------------------------------------
    def _add(self, kind: str, rel: str, node: ast.AST, name: str, data: dict, tokens: Iterable[str]) -> CodeFact:
        line = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", line) or line
        fid = re.sub(r"[^A-Za-z0-9_.:/{}-]", "_", f"{self.service}:{kind}:{name}:{line}")
        fact = CodeFact(
            id=fid, kind=kind, service=self.service, file=rel, line=line, end_line=end,
            name=name, data=data, tokens=sorted(set(tokens)),
        )
        self.index.facts.append(fact)
        return fact

    def _resolve(self, node: Optional[ast.AST]) -> Any:
        """Literal value, or the value of a constant the expression names."""
        if node is None:
            return None
        v = _lit(node)
        if v is not None:
            return v
        if isinstance(node, ast.Name) and node.id in self.constants:
            return self.constants[node.id]
        return None

    # -- passes -----------------------------------------------------------
    def load(self) -> None:
        for path in sorted(self.dir.rglob("*.py")):
            if SKIP_DIRS.intersection(path.relative_to(self.dir).parts):
                continue
            rel = str(path.relative_to(self.root))
            try:
                src = path.read_text()
                tree = ast.parse(src, filename=rel)
            except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as e:
                self.index.warnings.append(f"Skipped {rel}: {type(e).__name__}")
                self.index.incomplete.add(self.service)
                continue
            self.index.files[rel] = src.split("\n")
            self.trees.append((rel, tree))
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    nm = node.targets[0].id
                    if nm.isupper():
                        val = _lit(node.value)
                        if val is not None:
                            self.constants[nm] = val
                        if nm.endswith("_URL") and (url := url_default(node.value, nm)):
                            self.urls[nm] = url
            for n in ast.walk(tree):
                if isinstance(n, ast.ClassDef):
                    self.classes.update({id(f): n.name for f in n.body if isinstance(f, FunctionNode)})
                elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.value, ast.Call):
                    cls = _name(n.value.func)
                    if cls[:1].isupper():
                        self.instances[ast.unparse(n.targets[0])] = cls
                if isinstance(n, ast.Call) and _name(n.func) in ("AsyncClient", "Client") and _kw(n, "headers") is not None:
                    self.default_headers = True

    def scan(self) -> None:
        self.routers = RouterMap(self)
        for rel, tree in self.trees:
            self._scan_module(rel, tree)
        for rel, tree in self.trees:
            self._follow_responses(rel, tree)

    def _scan_module(self, rel: str, tree: ast.Module) -> None:
        lines = self.index.files[rel]
        url_consts: dict[str, str] = dict(self.urls)
        default_base: Optional[str] = None

        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                nm, val = node.targets[0].id, node.value
                if nm.isupper():
                    lit = _lit(val)
                    if lit is not None:
                        comment = lines[node.lineno - 1].split("#", 1)[1].strip() if "#" in lines[node.lineno - 1] else ""
                        self._add("constant", rel, node, nm, {"value": lit, "comment": comment}, tokenize(nm, comment))
                    if nm.endswith("_URL") and (url := url_default(val, nm)):
                        url_consts[nm] = url

        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and _name(n.func) == "AsyncClient":
                b = _kw(n, "base_url")
                if isinstance(b, ast.Name) and b.id in url_consts:
                    default_base = url_consts[b.id]

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                self._class(rel, node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._function(rel, node)
                self._calls(rel, node, url_consts, default_base)

    def _class(self, rel: str, node: ast.ClassDef) -> None:
        bases = {_name(b) for b in node.bases}
        if "BaseModel" in bases:
            fields = []
            # Settings that rename fields or accept extra ones: the field list is then not the whole contract.
            custom = len(node.bases) > 1
            for st in node.body:
                if isinstance(st, ast.ClassDef) and st.name == "Config":
                    custom = True
                if isinstance(st, ast.Assign) and any(_name(t) == "model_config" for t in st.targets):
                    custom = True
                if isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                    if st.target.id == "model_config":
                        custom = True
                        continue
                    alias, has_default = None, st.value is not None
                    if isinstance(st.value, ast.Call) and _name(st.value.func) == "Field":
                        alias = _lit(_kw(st.value, "alias"))
                        first = st.value.args[0] if st.value.args else _kw(st.value, "default")
                        ellipsis = isinstance(first, ast.Constant) and first.value is Ellipsis
                        has_default = (first is not None and not ellipsis) or _kw(st.value, "default_factory") is not None
                    elif isinstance(st.value, ast.Constant) and st.value.value is Ellipsis:
                        has_default = False
                    fields.append({"name": st.target.id, "type": ast.unparse(st.annotation), "required": not has_default, "alias": alias})
            self._add("model", rel, node, node.name, {"fields": fields, "custom": custom}, tokenize(node.name, *[f["name"] for f in fields]))
        elif any("Enum" in b for b in bases):
            members = [t.id for st in node.body if isinstance(st, ast.Assign) for t in st.targets if isinstance(t, ast.Name)]
            self._add("enum", rel, node, node.name, {"members": members}, tokenize(node.name, *members))

    def _function(self, rel: str, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # Event subscriptions: @subscribe("topic")
        for d in fn.decorator_list:
            if isinstance(d, ast.Call) and _name(d.func) == "subscribe" and d.args:
                topic = _lit(d.args[0])
                if isinstance(topic, str):
                    args = [a.arg for a in fn.args.args if a.arg != "self"]
                    reads = key_reads(fn, args[0]) if args else []
                    self._add("subscribe", rel, d, topic, {"topic": topic, "handler": fn.name, "reads": reads,
                                                           "end": fn.end_lineno}, tokenize(topic, fn.name))

        # Routes: @router.post("/path", status_code=..., response_model=...)
        for d in fn.decorator_list:
            if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in HTTP_METHODS):
                continue
            prefixes = self.routers.prefixes(rel, d.func.value)
            if not prefixes:
                continue
            sub = _lit(d.args[0]) if d.args else ""
            for n, prefix in enumerate(prefixes):       # a router mounted twice serves both paths
                self._route(rel, fn, d, (prefix + (sub or "")) or "/", guards=n == 0)

    def _route(self, rel: str, fn: ast.FunctionDef | ast.AsyncFunctionDef, d: ast.Call, path: str, guards: bool) -> None:
        method = d.func.attr.upper()
        status = _lit(_kw(d, "status_code")) or 200
        rm = _kw(d, "response_model")
        deps = _kw(d, "dependencies")
        params = self._params(fn)
        used = sorted((_names_in(fn) | (_names_in(deps) if deps is not None else set())) & set(self.constants))
        data = {
            "method": method,
            "path": path,
            "path_norm": normalize_path(path),
            "status_code": status,
            "response_model": ast.unparse(rm) if rm is not None else None,
            "handler": fn.name,
            "params": params,
            "dependencies": ast.unparse(deps) if deps is not None else None,
            "docstring": ast.get_docstring(fn) or "",
            "constants_used": {c: self.constants[c] for c in used},
            "deprecated": _lit(_kw(d, "deprecated")) is True,
        }
        self._add("route", rel, fn, f"{method} {path}", data,
                  tokenize(path, fn.name, data["docstring"], data["dependencies"], *used))
        if not guards:
            return
        # Guards inside the handler: if <cond>: raise HTTPException(status_code=..., detail=...)
        for st in ast.walk(fn):
            if isinstance(st, ast.If):
                for r in st.body:
                    if isinstance(r, ast.Raise) and isinstance(r.exc, ast.Call) and _name(r.exc.func) == "HTTPException":
                        detail = _lit(_kw(r.exc, "detail")) or ""
                        cond = ast.unparse(st.test)
                        c_used = sorted(_names_in(st.test) & set(self.constants))
                        self._add("guard", rel, st, f"{fn.name}: {detail}", {
                            "condition": cond, "status": _lit(_kw(r.exc, "status_code")), "detail": detail,
                            "route": f"{method} {path}", "constants_used": {c: self.constants[c] for c in c_used},
                        }, tokenize(cond, detail, fn.name, *c_used))

    def _params(self, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict]:
        args = fn.args.args
        defaults = [None] * (len(args) - len(fn.args.defaults)) + list(fn.args.defaults)
        out = []
        for a, d in zip(args, defaults):
            if a.arg == "self":
                continue
            p: dict[str, Any] = {"name": a.arg, "annotation": ast.unparse(a.annotation) if a.annotation else None}
            if isinstance(d, ast.Call) and _name(d.func) in ("Header", "Query", "Path", "Body", "Cookie"):
                p["source"] = _name(d.func).lower()
                first = d.args[0] if d.args else None
                p["required"] = isinstance(first, ast.Constant) and first.value is Ellipsis
                p["default"] = None if p["required"] else self._resolve(first)
                p["alias"] = _lit(_kw(d, "alias"))
                for bound in ("le", "ge", "lt", "gt", "max_length", "min_length"):
                    v = _kw(d, bound)
                    if v is not None:
                        p[bound] = self._resolve(v)
                        if isinstance(v, ast.Name):
                            p[f"{bound}_const"] = v.id
                if isinstance(first, ast.Name):
                    p["default_const"] = first.id
            else:
                p["source"] = "auto"
                p["required"] = d is None
                p["default"] = _lit(d) if d is not None else None
            out.append(p)
        return out

    def _calls(self, rel: str, fn: ast.FunctionDef | ast.AsyncFunctionDef, url_consts: dict[str, str], default_base: Optional[str]) -> None:
        for n in ast.walk(fn):
            if not isinstance(n, ast.Call):
                continue
            fname = _name(n.func)
            # Event publishing: publish("topic", ...)
            if fname == "publish" and n.args:
                topic = self._resolve(n.args[0])
                if isinstance(topic, str):
                    payload = n.args[1] if len(n.args) == 2 and not n.keywords else None
                    self._add("publish", rel, n, topic, {"topic": topic, "function": fn.name, "keys": dict_keys(payload, fn)},
                              tokenize(topic, fn.name))
                else:
                    self.index.dynamic_topics.add(self.service)
                continue
            # Outbound HTTP: <client>.post("/path") or .get(f"{X_URL}/path")
            if not (isinstance(n.func, ast.Attribute) and n.func.attr in HTTP_METHODS and n.args):
                continue
            arg = n.args[0]
            base, path = default_base, None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                path = arg.value
            elif isinstance(arg, ast.JoinedStr):
                parts = []
                for i, v in enumerate(arg.values):
                    if isinstance(v, ast.Constant):
                        parts.append(str(v.value))
                    elif i == 0 and isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name) and v.value.id in url_consts:
                        base = url_consts[v.value.id]
                    else:
                        parts.append("{}")
                path = "".join(parts)
            sends = call_sends(n, path or "", fn)
            path = (path or "").split("?")[0]
            if not path.startswith("/") or not base:
                continue
            host = re.sub(r"^https?://", "", base).split(":")[0].split("/")[0]
            method = n.func.attr.upper()
            if self.default_headers:
                sends["headers"] = None
            reads, returns = response_use(fn, n)
            fact = self._add("http_call", rel, n, f"{method} {path}", {
                "method": method, "path": path, "path_norm": normalize_path(path),
                "target_service": host, "base_url": base, "function": fn.name, "sends": sends,
                "reads": [{**r, "file": rel, "function": fn.name} for r in reads],
            }, tokenize(path, fn.name, host))
            if returns:
                self.wrappers.setdefault((self.classes.get(id(fn)), fn.name), []).append(fact)

    def _follow_responses(self, rel: str, tree: ast.Module) -> None:
        """`order = await orders.get(id)` then `order["x"]`: credit the read to the call inside `get`."""
        for fn in ast.walk(tree):
            if not isinstance(fn, FunctionNode):
                continue
            for var, call in awaited_results(fn):
                f = call.func
                if isinstance(f, ast.Attribute):
                    cls = self.instances.get(ast.unparse(f.value))
                    facts = self.wrappers.get((cls, f.attr)) if cls else None
                else:
                    facts = self.wrappers.get((None, _name(f)))
                if facts and len(facts) == 1:       # a wrapper making several calls is ambiguous
                    facts[0].data["reads"] += [{**r, "file": rel, "function": fn.name} for r in key_reads(fn, var)]


def build_code_index(root: Path, services: dict[str, dict]) -> CodeIndex:
    index = CodeIndex(root=root)
    scanners = []
    for name, cfg in services.items():
        s = _ServiceScanner(root, name, root / cfg["path"], index)
        s.load()
        scanners.append(s)
    for s in scanners:
        s.scan()
    return index
