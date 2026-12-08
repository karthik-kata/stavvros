"""Drift between services: what one side sends or reads against what the other side provides.

All rules here are deterministic. Whenever a payload cannot be read from the code, the rule
stays quiet rather than guessing.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from ..models import CodeFact, Detection, Excerpt, Finding, SideRef

SCALARS = re.compile(r"^(Optional\[)?(str|int|float|bool|UUID|date|datetime)\]?$")
SET_BY_CLIENT = {"host", "user-agent", "content-type", "content-length", "accept"}


def _and(names: list[str]) -> str:
    return ", ".join(names)


def _at(file: str, line: int) -> str:
    return f"{Path(file).name}:{line}"


class IntegrationRules:
    """Mixed into `Detector`, which provides the code index, owners, ids and actions."""

    def _line_side(self, service: str, file: str, symbol: str, lines_hit: list[int]) -> SideRef:
        source = self.code.files[file]
        first = min(lines_hit)
        start = max(1, first - 2)
        end = min(len(source), max(lines_hit) + 2, start + 8)
        return SideRef(path=file, line=first, label=f"{service} · {symbol}", owner=self._owner(service),
                       excerpt=Excerpt(path=file, start_line=start, highlight=lines_hit, lines=source[start - 1:end]))

    def _integration(self, *, fid: str, kind: str, category: str, severity: str, service: str, doc_value: str, code_value: str,
                     code: SideRef, related: Optional[SideRef], who: str, rule: str, fact_ids: list[str], reasoning: str,
                     fix_label: str, context: dict[str, Any]) -> Finding:
        f = Finding(
            id=fid, kind=kind, category=category, severity=severity, title="", impact="", doc_value=doc_value, code_value=code_value,
            service=service, code=code, doc=None, related=related, callers=[f"{who} ({_at(code.path, code.line)})"],
            detection=Detection(engine="ast", rule=rule, confidence=0.9, fact_ids=fact_ids, reasoning=reasoning),
            actions=self._actions(kind, fix_label), fixes={"update_code": None, "update_doc": None},
        )
        f.__dict__["_ctx"] = context
        return f

    # -- one call against the route it reaches -------------------------------
    def _check_contract(self, call: CodeFact, route: CodeFact) -> list[Finding]:
        return [f for f in (self._deprecated(call, route), self._request(call, route)) if f] + self._response(call, route)

    def _call_side(self, call: CodeFact) -> SideRef:
        return self._code_side(call)

    def _deprecated(self, call: CodeFact, route: CodeFact) -> Optional[Finding]:
        if not route.data.get("deprecated"):
            return None
        target = route.service
        note = f" Its description says: “{route.data['docstring']}”" if route.data.get("docstring") else ""
        return self._integration(
            fid=self._id("deprecated_call", call.file, call.data["function"], call.data["path_norm"], call.data["method"]),
            kind="deprecated_call", category="integration", severity="medium", service=call.service,
            doc_value=route.name, code_value="marked deprecated", code=self._call_side(call), related=self._code_side(route),
            who=f"{call.service}.{call.data['function']}", rule="INTEGRATION-DEPRECATED", fact_ids=[call.id, route.id],
            reasoning=f"{call.service} calls {route.name}, which {target} declares with deprecated=True.{note}",
            fix_label="Move the caller off it",
            context={"subject": "Deprecated call", "endpoint": route.name, "target": target, "caller": call.service},
        )

    def _request_body(self, route: CodeFact) -> Optional[CodeFact]:
        """The one model a route reads its body from, or None when that cannot be told."""
        params = route.data["params"]
        if any(p.get("source") == "body" for p in params):
            return None
        models = {m.name: m for m in self.code.of("model", route.service)}
        bodies = [models[p["annotation"]] for p in params if p.get("source") == "auto" and p.get("annotation") in models]
        return bodies[0] if len(bodies) == 1 and not bodies[0].data.get("custom") else None

    def _request(self, call: CodeFact, route: CodeFact) -> Optional[Finding]:
        sends = call.data["sends"]
        missing: list[str] = []
        unknown: list[str] = []
        facts = [call.id, route.id]
        why: list[str] = []

        model = self._request_body(route)
        if model and sends["body"] is not None:
            fields = model.data["fields"]
            known = {n for f in fields for n in (f["name"], f.get("alias")) if n}
            lacking = [f.get("alias") or f["name"] for f in fields
                       if f["required"] and not ({f["name"], f.get("alias")} & set(sends["body"]))]
            extra = [k for k in sends["body"] if k not in known]
            if lacking or extra:
                facts.append(model.id)
                why.append(f"{route.name} reads its body as {model.name}.")
            if lacking:
                why.append(f"The call does not send {_and(lacking)}, which {model.name} requires.")
            if extra:
                why.append(f"The call sends {_and(extra)}, which {model.name} does not have.")
            missing += lacking
            unknown += extra

        if sends["headers"] is not None:
            sent = {h.lower() for h in sends["headers"]}
            for p in route.data["params"]:
                if p.get("source") != "header" or not p.get("required"):
                    continue
                name = p.get("alias") or p["name"].replace("_", "-")
                if name.lower() not in sent | SET_BY_CLIENT:
                    missing.append(f"{name} header")
                    why.append(f"{route.name} requires the {name} header, and the call does not set it.")

        if sends["query"] is not None:
            in_path = set(re.findall(r"\{(\w+)[^}]*\}", route.data["path"]))
            for p in route.data["params"]:
                query = p.get("source") == "query" or (p.get("source") == "auto" and SCALARS.match(p.get("annotation") or ""))
                name = p.get("alias") or p["name"]
                if query and p.get("required") and p["name"] not in in_path and name not in sends["query"]:
                    missing.append(name)
                    why.append(f"{route.name} requires the query parameter {name}, and the call does not pass it.")

        if not missing and not unknown:
            return None
        return self._integration(
            fid=self._id("request_mismatch", call.file, call.data["function"], call.data["path_norm"], call.data["method"]),
            kind="request_mismatch", category="integration", severity="critical" if missing else "low", service=call.service,
            doc_value=f"sends {_and(unknown)}" if unknown else f"no {_and(missing)}",
            code_value=f"requires {_and(missing)}" if missing else "no such field",
            code=self._call_side(call), related=self._code_side(model or route),
            who=f"{call.service}.{call.data['function']}", rule="INTEGRATION-REQUEST", fact_ids=facts, reasoning=" ".join(why),
            fix_label="Fix what the caller sends",
            context={"subject": "Request mismatch", "endpoint": route.name, "target": route.service,
                     "caller": f"{call.service} ({call.data['function']})", "missing": _and(missing), "unknown": _and(unknown)},
        )

    def _response(self, call: CodeFact, route: CodeFact) -> list[Finding]:
        name = route.data.get("response_model")
        model = next((m for m in self.code.of("model", route.service) if m.name == name), None)
        if not model or model.data.get("custom"):
            return []
        fields = [f["name"] for f in model.data["fields"]]
        # "detail" is what FastAPI puts in an error body, whatever the route returns on success
        known = set(fields) | {f["alias"] for f in model.data["fields"] if f.get("alias")} | {"detail"}
        readers: dict[tuple[str, str], list[dict]] = {}
        for r in call.data["reads"]:
            if r["key"] not in known:
                readers.setdefault((r["file"], r["function"]), []).append(r)
        out = []
        for (file, function), reads in readers.items():
            keys = list(dict.fromkeys(r["key"] for r in reads))
            hard = any(r["required"] for r in reads)
            out.append(self._integration(
                fid=self._id("response_mismatch", call.file, call.data["function"], call.data["path_norm"], file, function),
                kind="response_mismatch", category="integration", severity="high", service=call.service,
                doc_value=_and(keys), code_value=f"not in {model.name}",
                code=self._line_side(call.service, file, function, sorted({r["line"] for r in reads})),
                related=self._code_side(model), who=f"{call.service}.{function}", rule="INTEGRATION-RESPONSE",
                fact_ids=[call.id, route.id, model.id],
                reasoning=f"{function} reads {_and(keys)} from the answer to {route.name}. {route.service} returns {model.name}, "
                          f"whose fields are {_and(fields)}.",
                fix_label="Fix what the caller reads",
                context={"subject": "Response mismatch", "endpoint": route.name, "target": route.service,
                         "caller": f"{call.service} ({function})", "missing": _and(keys), "hard": hard},
            ))
        return out

    # -- events: the listener against the publisher --------------------------
    def _check_events(self) -> list[Finding]:
        out = []
        for sub in self.code.of("subscribe"):
            topic = sub.data["topic"]
            publishers = [p for p in self.code.of("publish") if p.data["topic"] == topic]
            listener = f"{sub.service}.{sub.data['handler']}"
            if not publishers:
                owner = topic.split(".")[0]
                # Only a topic named after a scanned service is expected to be published here.
                if owner not in self.services or owner in self.code.incomplete or self.code.dynamic_topics:
                    continue
                out.append(self._integration(
                    fid=self._id("event_no_publisher", sub.file, sub.data["handler"], topic),
                    kind="event_no_publisher", category="events", severity="medium", service=sub.service,
                    doc_value=topic, code_value="nothing publishes it", code=self._code_side(sub), related=None, who=listener,
                    rule="EVENTS-NO-PUBLISHER", fact_ids=[sub.id],
                    reasoning=f"{sub.service} listens to {topic}, and no publish(“{topic}”) exists in {owner} or any other service.",
                    fix_label="Publish it, or drop the listener",
                    context={"subject": "No publisher", "topic": topic, "caller": f"{sub.service} ({sub.data['handler']})", "target": owner},
                ))
                continue
            if any(p.data["keys"] is None for p in publishers):
                continue
            sent = list(dict.fromkeys(k for p in publishers for k in p.data["keys"]))
            reads = [r for r in sub.data["reads"] if r["key"] not in sent]
            if not reads:
                continue
            keys = list(dict.fromkeys(r["key"] for r in reads))
            hard = any(r["required"] for r in reads)
            out.append(self._integration(
                fid=self._id("event_payload_mismatch", sub.file, sub.data["handler"], topic),
                kind="event_payload_mismatch", category="events", severity="high" if hard else "medium", service=sub.service,
                doc_value=_and(keys), code_value=f"sends {_and(sent) or 'nothing'}",
                code=self._line_side(sub.service, sub.file, sub.data["handler"], sorted({r["line"] for r in reads})),
                related=self._code_side(publishers[0]), who=listener, rule="EVENTS-PAYLOAD",
                fact_ids=[sub.id] + [p.id for p in publishers],
                reasoning=f"{sub.data['handler']} reads {_and(keys)} from {topic}. {publishers[0].service} publishes it with "
                          f"{_and(sent) or 'an empty payload'}.",
                fix_label="Fix the publisher or the listener",
                context={"subject": "Event payload", "topic": topic, "missing": _and(keys), "hard": hard,
                         "caller": f"{sub.service} ({sub.data['handler']})", "target": publishers[0].service},
            ))
        return out
